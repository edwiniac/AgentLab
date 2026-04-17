import asyncio

import pytest

from core.environment import InMemoryEnvironment


async def test_read_returns_none_for_missing_key():
    env = InMemoryEnvironment()
    assert await env.read("missing") is None


async def test_write_then_read():
    env = InMemoryEnvironment()
    await env.write("alpha", 42)
    assert await env.read("alpha") == 42


async def test_write_overwrites():
    env = InMemoryEnvironment()
    await env.write("k", "first")
    await env.write("k", "second")
    assert await env.read("k") == "second"


async def test_append_and_read_log():
    env = InMemoryEnvironment()
    await env.append("trail", {"score": 0.8})
    await env.append("trail", {"score": 0.9})
    log = await env.read_log("trail")
    assert len(log) == 2
    assert log[0] == {"score": 0.8}


async def test_snapshot_captures_state_and_logs():
    env = InMemoryEnvironment()
    await env.write("flag", True)
    await env.append("trail", "a")
    snap = await env.snapshot()
    assert snap["state"]["flag"] is True
    assert snap["logs"]["trail"] == ["a"]


async def test_subscribe_receives_new_entries():
    env = InMemoryEnvironment()
    received = []

    async def subscriber():
        async for entry in env.subscribe("board"):
            received.append(entry)
            if len(received) == 2:
                return

    task = asyncio.create_task(subscriber())
    await asyncio.sleep(0)   # yield so subscriber starts
    await env.append("board", "prop-1")
    await env.append("board", "prop-2")
    await asyncio.wait_for(task, timeout=1.0)

    assert received == ["prop-1", "prop-2"]


async def test_log_length():
    env = InMemoryEnvironment()
    assert await env.log_length("x") == 0
    await env.append("x", 1)
    await env.append("x", 2)
    assert await env.log_length("x") == 2


async def test_concurrent_appends_are_safe():
    env = InMemoryEnvironment()

    async def writer(value):
        await env.append("shared", value)

    await asyncio.gather(*[writer(i) for i in range(50)])
    assert await env.log_length("shared") == 50
