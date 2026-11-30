"""The integration sends byte-for-byte the requests of the module web UI.

Reference bodies were observed on 2026-11-26 by driving the original
management.html (module firmware 0.42) in a browser against the fake module,
and decoding the request bodies the browser sent:

  + on the set point (20.5 -> 21.0 degC)   /ajax/set-register  key=002&memory=1&regId=50&value=42
  + on the power (2 -> 3)                  /ajax/set-register  key=002&memory=1&regId=51&value=3
  - on the room fan (100 % -> 95 %)        /ajax/set-register  key=002&memory=1&regId=55&value=9
  on/off button, then confirm              /ajax/get-registers key=022
  periodic read of the runtime tab         /ajax/get-registers key=020&category=2
  periodic read of the preferences tab     /ajax/get-registers key=020&category=11

Every request carried "Content-Type: application/json; charset=UTF-8" and every
write or toggle was answered with {"result": true}. The web UI never had two
requests in flight at the same time. The aiopelletstove library sends the same
bodies with the standard form Content-Type, which module firmware 0.42 accepts
(verified on 2026-11-30), and reads each written register back.
"""

from custom_components.invicta_winet.api import InvictaApiClient

from .fake_winet import FakeWinet


def bodies(fake: FakeWinet, path: str) -> list[str]:
    """Raw bodies received on one endpoint."""
    return [r.raw_body for r in fake.requests_to(path)]


async def test_poll_matches_webapp(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A poll reads the preferences and runtime categories like the web UI tabs.

    The runtime category comes last, so that the status is as fresh as possible.
    """
    await api.poll()
    assert bodies(fake, "/ajax/get-registers") == ["key=020&category=11", "key=020&category=2"]


async def test_set_point_matches_webapp(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Setting 21.0 degC sends the body of the web UI + button."""
    await api.set_temperature(21.0)
    assert bodies(fake, "/ajax/set-register") == ["key=002&memory=1&regId=50&value=42"]


async def test_power_matches_webapp(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Setting power 3 sends the body of the web UI + button."""
    await api.set_power(3)
    assert bodies(fake, "/ajax/set-register") == ["key=002&memory=1&regId=51&value=3"]


async def test_room_fan_matches_webapp(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Setting the room fan to raw 9 (95 %) sends the body of the web UI - button."""
    await api.set_fan_speed(9)
    assert bodies(fake, "/ajax/set-register") == ["key=002&memory=1&regId=55&value=9"]


async def test_on_off_matches_webapp(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Turning off a running stove sends the body of the web UI on/off button."""
    fake.registers[2] = 4
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    # The status is read twice first (key=020&category=2, as the web UI polls), then 022.
    assert bodies(fake, "/ajax/get-registers") == [
        "key=020&category=2",
        "key=020&category=2",
        "key=022",
    ]
