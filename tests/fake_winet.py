"""Fake Winet Control module, modelled on a real one (firmware 0.42, product model 1).

It answers the AJAX endpoints of the module web UI the way the real module does:
registers are returned per category, writes change the stored values, and key 022
toggles the stove on and off. It also records every request, detects overlapping
requests (the original web UI sends them one at a time) and can inject faults.

Run it standalone with ``python -m tests.fake_winet`` from the repository root, or
build it in-process with ``FakeWinet().make_app()`` in tests.

Control endpoints (standalone use), all POST with a JSON body:
  /_fake/fault     {"mode": "<fault>", "count": n, "delay": s}   n = -1 for permanent
  /_fake/clear     {}                                            remove faults
  /_fake/registers {"2": 4, "3": 8}                              set raw register values
and GET /_fake/stats returns request counters.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass, field
import json
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

KEY_POLL_DATA = "020"
KEY_SET_REGISTER = "002"
KEY_CHANGE_STATUS = "022"

REG_STATUS = 2
STATUS_OFF = 0
STATUS_WAIT_FOR_FLAME = 1
STATUS_FINAL_CLEANING = 6

# Register 242 is returned with every category by the real module.
REG_ALWAYS = 242

# Register ids returned per category, as read from a real module (product model 1).
CATEGORY_REGISTERS: dict[int, list[int]] = {
    2: [0, 1, 2, 3, 50, 51],  # runtime
    3: [65, *range(67, 130)],  # chrono
    4: [59, 60, 61, 62, 63, 64],  # clock
    5: [],  # counters: empty without a technician login
    11: [52, 53, 54, 55, 56, 57, 58],  # preferences
}

# Raw register values read from a real module on 2026-11-26.
DEFAULT_REGISTERS: dict[int, int] = {
    0: 38,  # ambient temperature, 0.5 degC steps (19.0)
    1: 0,
    2: 7,  # status: stand-by
    3: 0,  # alarm bits
    50: 41,  # temperature set point, 0.5 degC steps (20.5)
    51: 2,  # power set point
    52: 1,  # stand-by mode
    53: 1,  # buzzer mode
    54: 8,  # pellet type (offset -7)
    55: 10,  # room fan, 50 + 5 * value percent (100 %)
    56: 1,  # display language
    57: 1,  # soft mode
    58: 1,  # KCC control type
    59: 4,  # clock: day of week
    60: 25,  # clock: hours (BCD)
    61: 51,  # clock: minutes (BCD)
    62: 38,  # clock: day of month (BCD)
    63: 17,  # clock: month (BCD)
    64: 38,  # clock: year (BCD, offset 2000)
    65: 0,  # chrono enabled
    242: 0,
}
for _reg in range(67, 130):
    DEFAULT_REGISTERS.setdefault(_reg, 0)
for _reg in (68, 69, 70, 71, 73, 74, 75, 76, 78, 79, 87, 88, 96, 97, 105, 106):
    DEFAULT_REGISTERS[_reg] = 144  # chrono time slot unset
for _reg in range(114, 130, 2):
    DEFAULT_REGISTERS[_reg] = 3  # chrono power
    DEFAULT_REGISTERS[_reg + 1] = 40  # chrono set point (20.0 degC)

FAULT_MODES = (
    "garbage",  # 200 with a body that is not JSON
    "missing_register",  # drop the status register from the response
    "unknown_status",  # report status 42
    "slow",  # wait `delay` seconds before answering
    "drop",  # close the connection without answering
    "http_500",  # answer with HTTP 500
    "trailing_headers",  # act normally, but append a stray HTTP header block to the JSON body
    "wrong_category",  # label the registers answer with another category number
)

# Seen on the real module (firmware 0.42) after a 022 toggle, on 2026-11-29: the
# JSON acknowledgement followed by the start of a second HTTP response.
STRAY_HEADERS = (
    "HTTP/1.1 200 OK\r\nServer: NetSoftware-httpd/0.3\r\nContent-Type: application/json\r\n\r\n"
)

STATUS_RESPONSE = {
    "status": 5,
    "fwUpdate": False,
    "apConnected": 0,
    "lastDisconnectReason": 8,
    "lastCloudError": 0,
    "currentApIp": "192.168.10.1",
    "currentIp": "127.0.0.1",
    "currentMask": "255.255.255.0",
    "currentGw": "127.0.0.1",
    "inetTime": "2026-11-26 18:37",
    "inetWeekDay": 4,
    "client": 2,
    "network": "FAKE",
    "signal": 4,
    "rssi": -52,
    "fwVer": "0.42",
    "boot": 2,
}


@dataclass
class Fault:
    """A fault applied to the next `count` register requests (-1: until cleared)."""

    mode: str
    count: int = 1
    delay: float = 0.0


@dataclass
class RequestRecord:
    """One AJAX request received by the fake module."""

    path: str
    form: dict[str, str]
    raw_body: str
    content_type: str
    overlapped: bool


@dataclass
class FakeWinet:
    """In-memory state and HTTP handlers of the fake module."""

    model: int = 1
    signal: int = 4
    auth_level: int = 0
    name: str = "NO NAME"
    # Identifier given in the UDP discovery answer ("###discover", port 1025).
    module_id: str = "WINET-0000F00D"
    discovery_answers: bool = True
    webapp_dir: Path | None = None
    verbose: bool = False
    # False: 022 is acknowledged but the status does not change, as a real stove
    # that shows the effect of a toggle only a minute or more later.
    react_to_toggle: bool = True
    registers: dict[int, int] = field(default_factory=lambda: dict(DEFAULT_REGISTERS))
    module_status: dict = field(default_factory=lambda: dict(STATUS_RESPONSE))
    requests: list[RequestRecord] = field(default_factory=list)
    faults: list[Fault] = field(default_factory=list)
    in_flight: int = 0
    max_in_flight: int = 0
    overlaps: int = 0

    # ----- test helpers -----

    def add_fault(self, mode: str, count: int = 1, delay: float = 0.0) -> None:
        """Queue a fault for the next register requests."""
        if mode not in FAULT_MODES:
            raise ValueError(f"Unknown fault mode {mode!r}, expected one of {FAULT_MODES}")
        self.faults.append(Fault(mode, count, delay))

    def clear_faults(self) -> None:
        """Remove every pending fault."""
        self.faults.clear()

    def requests_to(self, path: str) -> list[RequestRecord]:
        """Requests received on one endpoint, oldest first."""
        return [r for r in self.requests if r.path == path]

    def stats(self) -> dict:
        """Request counters."""
        return {
            "requests": len(self.requests),
            "max_in_flight": self.max_in_flight,
            "overlaps": self.overlaps,
        }

    # ----- internals -----

    def _next_fault(self) -> Fault | None:
        if not self.faults:
            return None
        fault = self.faults[0]
        if fault.count > 0:
            fault.count -= 1
            if fault.count == 0:
                self.faults.pop(0)
        return fault

    def _registers_payload(self, category: int) -> dict:
        ids = [*CATEGORY_REGISTERS.get(category, []), REG_ALWAYS]
        params = [[reg, self.registers.get(reg, 0)] for reg in ids]
        return {
            "params": params,
            "cat": category,
            "signal": self.signal,
            "bk": 0,
            "authLevel": self.auth_level,
            "model": self.model,
            "name": self.name,
        }

    async def _begin(self, request: web.Request) -> dict[str, str]:
        """Record the request and decode its body.

        The web UI and ha-invicta send a urlencoded body labelled application/json,
        so the body is decoded as a form whatever the Content-Type.
        """
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        overlapped = self.in_flight > 1
        if overlapped:
            self.overlaps += 1
        raw_body = await request.text()
        form = dict(parse_qsl(raw_body))
        self.requests.append(
            RequestRecord(
                request.path, form, raw_body, request.headers.get("Content-Type", ""), overlapped
            )
        )
        if self.verbose:
            flag = " OVERLAP" if overlapped else ""
            print(f"{request.path} {form}{flag}", flush=True)
        return form

    def _end(self) -> None:
        self.in_flight -= 1

    @staticmethod
    def _json_answer(payload: dict, fault: Fault | None) -> web.Response:
        """Answer with a JSON body, followed by stray headers for the trailing_headers fault."""
        if fault is not None and fault.mode == "trailing_headers":
            text = json.dumps(payload, separators=(",", ":")) + STRAY_HEADERS
            return web.Response(text=text, content_type="application/json")
        return web.json_response(payload)

    async def _apply_fault(
        self, request: web.Request, fault: Fault | None
    ) -> web.StreamResponse | None:
        """Return a faulty response, or None to answer normally."""
        if fault is None:
            return None
        if fault.mode == "slow":
            await asyncio.sleep(fault.delay)
            return None
        if fault.mode == "garbage":
            return web.Response(
                text="File: '/ajax/get-registers' Not Found!", content_type="text/html"
            )
        if fault.mode == "http_500":
            return web.Response(status=500, text="Internal error")
        if fault.mode == "drop":
            # Close the socket: the client sees the connection reset with no answer.
            if request.transport is not None:
                request.transport.close()
            return web.Response()
        return None

    # ----- handlers -----

    async def get_registers(self, request: web.Request) -> web.StreamResponse:
        """POST /ajax/get-registers: read a category (020) or toggle on/off (022)."""
        form = await self._begin(request)
        try:
            fault = self._next_fault()
            faulty = await self._apply_fault(request, fault)
            if faulty is not None:
                return faulty
            if form.get("key") == KEY_CHANGE_STATUS:
                status = self.registers[REG_STATUS]
                if self.react_to_toggle:
                    self.registers[REG_STATUS] = (
                        STATUS_WAIT_FOR_FLAME if status == STATUS_OFF else STATUS_FINAL_CLEANING
                    )
                return self._json_answer({"result": True}, fault)
            payload = self._registers_payload(int(form.get("category", 0) or 0))
            if fault is not None and fault.mode == "missing_register":
                payload["params"] = [p for p in payload["params"] if p[0] != REG_STATUS]
            if fault is not None and fault.mode == "wrong_category":
                payload["cat"] = payload["cat"] + 100
            if fault is not None and fault.mode == "unknown_status":
                payload["params"] = [
                    [reg, 42 if reg == REG_STATUS else value] for reg, value in payload["params"]
                ]
            return self._json_answer(payload, fault)
        finally:
            self._end()

    async def set_register(self, request: web.Request) -> web.StreamResponse:
        """POST /ajax/set-register: key=002&memory=1&regId=R&value=V."""
        form = await self._begin(request)
        try:
            fault = self._next_fault()
            faulty = await self._apply_fault(request, fault)
            if faulty is not None:
                return faulty
            self.registers[int(form["regId"])] = int(form["value"])
            return self._json_answer({"result": True}, fault)
        finally:
            self._end()

    async def get_status(self, request: web.Request) -> web.StreamResponse:
        """POST /ajax/get-status: module status (status.html)."""
        await self._begin(request)
        try:
            faulty = await self._apply_fault(request, self._next_fault())
            if faulty is not None:
                return faulty
            return web.json_response(self.module_status)
        finally:
            self._end()

    async def control_fault(self, request: web.Request) -> web.StreamResponse:
        body = await request.json()
        self.add_fault(body["mode"], int(body.get("count", 1)), float(body.get("delay", 0)))
        return web.json_response({"ok": True})

    async def control_clear(self, request: web.Request) -> web.StreamResponse:
        self.clear_faults()
        return web.json_response({"ok": True})

    async def control_registers(self, request: web.Request) -> web.StreamResponse:
        body = await request.json()
        for reg, value in body.items():
            self.registers[int(reg)] = int(value)
        return web.json_response({"ok": True})

    async def control_stats(self, request: web.Request) -> web.StreamResponse:
        return web.json_response(self.stats())

    async def index(self, request: web.Request) -> web.StreamResponse:
        raise web.HTTPFound("/index.html")

    async def start_discovery(
        self, host: str = "127.0.0.1", port: int = 0
    ) -> asyncio.DatagramTransport:
        """Answer UDP discovery on host:port like a module; port 0 picks a free one."""
        fake = self

        class Responder(asyncio.DatagramProtocol):
            def connection_made(self, transport: asyncio.BaseTransport) -> None:
                self.transport = transport

            def datagram_received(self, data: bytes, addr: tuple) -> None:
                if data.strip() == b"###discover" and fake.discovery_answers:
                    answer = f'WiNET {host} "{fake.module_id}"'
                    self.transport.sendto(answer.encode("ascii"), addr)

        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(Responder, local_addr=(host, port))
        return transport

    def make_app(self) -> web.Application:
        """Build the aiohttp application."""
        app = web.Application()
        app.router.add_post("/ajax/get-registers", self.get_registers)
        app.router.add_post("/ajax/set-register", self.set_register)
        app.router.add_post("/ajax/get-status", self.get_status)
        app.router.add_post("/_fake/fault", self.control_fault)
        app.router.add_post("/_fake/clear", self.control_clear)
        app.router.add_post("/_fake/registers", self.control_registers)
        app.router.add_get("/_fake/stats", self.control_stats)
        if self.webapp_dir is not None:
            app.router.add_get("/", self.index)
            app.router.add_static("/", self.webapp_dir)
        return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--model", type=int, default=1)
    parser.add_argument("--name", default="NO NAME", help="module name (16 ASCII characters)")
    parser.add_argument("--module-id", default="WINET-0000F00D", help="UDP discovery identifier")
    parser.add_argument(
        "--discovery-port", type=int, default=1025, help="UDP discovery port, 0 to disable"
    )
    parser.add_argument(
        "--webapp-dir",
        type=Path,
        help="serve the module web UI from this directory (not shipped with this repository)",
    )
    args = parser.parse_args()
    fake = FakeWinet(
        model=args.model,
        name=args.name,
        module_id=args.module_id,
        webapp_dir=args.webapp_dir,
        verbose=True,
    )
    app = fake.make_app()
    if args.discovery_port:

        async def discovery(app: web.Application):
            try:
                transport = await fake.start_discovery(args.host, args.discovery_port)
            except OSError as err:
                print(f"UDP discovery disabled, port {args.discovery_port}: {err}", flush=True)
                yield
                return
            yield
            transport.close()

        app.cleanup_ctx.append(discovery)
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
