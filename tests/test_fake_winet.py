"""Self-checks of the fake Winet module used by the other tests."""
import asyncio

import aiohttp

from custom_components.invicta.winet.const import WinetRegisterCategory, WinetRegisterKey
from custom_components.invicta.winet.winet import WinetAPILocal

from .fake_winet import FakeWinet


async def test_registers_per_category(winet: WinetAPILocal) -> None:
    """Each category returns its own registers plus register 242, like the real module."""
    result = await winet.get_registers(
        WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_11
    )
    assert [reg for reg, _ in result.params] == [52, 53, 54, 55, 56, 57, 58, 242]


async def test_overlapping_requests_are_detected(
    session: aiohttp.ClientSession, stove_host: str, fake: FakeWinet
) -> None:
    """Two requests in flight at the same time are counted as an overlap.

    Raw requests are used: the Winet client itself never overlaps requests.
    """
    fake.add_fault("slow", count=2, delay=0.2)
    url = f"http://{stove_host}/ajax/get-registers"

    async def read(category: str) -> None:
        async with session.post(url, data={"key": "020", "category": category}) as response:
            await response.read()

    await asyncio.gather(read("2"), read("11"))
    assert fake.max_in_flight == 2
    assert fake.overlaps == 1


async def test_sequential_requests_do_not_overlap(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """Requests sent one after the other are not overlaps."""
    for _ in range(3):
        await winet.get_registers(WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_2)
    assert fake.overlaps == 0
