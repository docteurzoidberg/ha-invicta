"""Requests sent by the low-level Winet client, compared with the module web UI.

The web UI (management.js) posts a urlencoded body labelled
"application/json; charset=utf-8" for every request:
  read a category      key=020&category=N
  write a register     key=002&memory=1&regId=R&value=V
  toggle on/off        key=022 (sent to /ajax/get-registers)
"""
from custom_components.invicta.winet.const import (
    WinetRegister,
    WinetRegisterCategory,
    WinetRegisterKey,
)
from custom_components.invicta.winet.model import WinetGetRegisterResult
from custom_components.invicta.winet.winet import WinetAPILocal

from .fake_winet import FakeWinet

JSON_CONTENT_TYPE = "application/json; charset=utf-8"


async def test_read_category(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """A category read sends key 020 and the category, and parses the answer."""
    result = await winet.get_registers(
        WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_2
    )

    assert isinstance(result, WinetGetRegisterResult)
    assert result.model == 1
    assert result.cat == 2
    assert dict(result.params)[2] == 7
    (request,) = fake.requests_to("/ajax/get-registers")
    assert request.form == {"key": "020", "category": "2"}
    assert request.content_type.lower() == JSON_CONTENT_TYPE


async def test_write_register(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """A register write sends key 002, memory 1, the register id and the raw value."""
    await winet.set_register(WinetRegister.POWER_SET, 3)

    (request,) = fake.requests_to("/ajax/set-register")
    assert request.form == {"key": "002", "memory": "1", "regId": "51", "value": "3"}
    assert request.content_type.lower() == JSON_CONTENT_TYPE
    assert fake.registers[51] == 3


async def test_toggle_status(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """The on/off toggle is key 022 alone, posted to get-registers."""
    fake.registers[2] = 0

    await winet.get_registers(WinetRegisterKey.CHANGE_STATUS)

    (request,) = fake.requests_to("/ajax/get-registers")
    assert request.form == {"key": "022"}
    assert fake.registers[2] == 1


async def test_toggle_answer_with_stray_headers(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """The real module may append a second HTTP header block to the 022 acknowledgement."""
    fake.add_fault("trailing_headers")

    assert await winet.get_registers(WinetRegisterKey.CHANGE_STATUS) is None
    assert fake.registers[2] == 6  # the toggle was applied (stand-by -> final cleaning)


async def test_read_answer_with_stray_headers(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """Trailing data after the JSON body of a read is ignored as well."""
    fake.add_fault("trailing_headers")

    result = await winet.get_registers(
        WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_2
    )
    assert dict(result.params)[2] == 7
