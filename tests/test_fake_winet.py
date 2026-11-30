"""Self-checks of the fake Winet module used by the other tests."""

import asyncio

import aiohttp

from .fake_winet import FakeWinet


async def read(session: aiohttp.ClientSession, host: str, category: str) -> dict:
    url = f"http://{host}/ajax/get-registers"
    async with session.post(url, data={"key": "020", "category": category}) as response:
        return await response.json(content_type=None)


async def test_registers_per_category(session: aiohttp.ClientSession, stove_host: str) -> None:
    """Each category returns its own registers plus register 242, like the real module."""
    answer = await read(session, stove_host, "11")
    assert [reg for reg, _ in answer["params"]] == [52, 53, 54, 55, 56, 57, 58, 242]


async def test_overlapping_requests_are_detected(
    session: aiohttp.ClientSession, stove_host: str, fake: FakeWinet
) -> None:
    """Two requests in flight at the same time are counted as an overlap."""
    fake.add_fault("slow", count=2, delay=0.2)
    await asyncio.gather(read(session, stove_host, "2"), read(session, stove_host, "11"))
    assert fake.max_in_flight == 2
    assert fake.overlaps == 1


async def test_sequential_requests_do_not_overlap(
    session: aiohttp.ClientSession, stove_host: str, fake: FakeWinet
) -> None:
    """Requests sent one after the other are not overlaps."""
    for _ in range(3):
        await read(session, stove_host, "2")
    assert fake.overlaps == 0
