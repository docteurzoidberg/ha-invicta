"""Self-checks of the fake Winet module used by the other tests."""
import asyncio

from custom_components.invicta.winet.const import WinetRegisterCategory, WinetRegisterKey
from custom_components.invicta.winet.winet import WinetAPILocal

from .fake_winet import FakeWinet


async def test_registers_per_category(winet: WinetAPILocal) -> None:
    """Each category returns its own registers plus register 242, like the real module."""
    result = await winet.get_registers(
        WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_11
    )
    assert [reg for reg, _ in result.params] == [52, 53, 54, 55, 56, 57, 58, 242]


async def test_overlapping_requests_are_detected(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """Two requests in flight at the same time are counted as an overlap."""
    fake.add_fault("slow", count=2, delay=0.2)
    await asyncio.gather(
        winet.get_registers(WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_2),
        winet.get_registers(WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_11),
    )
    assert fake.max_in_flight == 2
    assert fake.overlaps == 1


async def test_sequential_requests_do_not_overlap(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """Requests sent one after the other are not overlaps."""
    for _ in range(3):
        await winet.get_registers(WinetRegisterKey.POLL_DATA, WinetRegisterCategory.POLL_CATEGORY_2)
    assert fake.overlaps == 0
