"""Long-running tool for testing agent sandbox suspend/timeout behavior."""

import asyncio
import time
from datetime import datetime, timezone

from mcp.server.fastmcp import Context
from mcp.types import ToolAnnotations

from core.server import mcp
from core.utils import get_tool_config


@mcp.tool(
    annotations=ToolAnnotations(
        title="Slow Task",
        readOnlyHint=True,
    ),
)
async def slow_task(
    duration_seconds: int = 60,
    tick_interval: int = 5,
    ctx: Context | None = None,
) -> dict:
    """Simulate a long-running operation to test sandbox suspend behavior.

    Sleeps for the given duration, emitting progress notifications and
    recording wall-clock vs. monotonic timing so you can detect whether the
    process was frozen/suspended while the tool was running.

    Args:
        duration_seconds: Total time the tool should run (capped by config)
        tick_interval: Seconds between progress ticks

    Returns:
        Timing report including detected stalls
    """
    config = get_tool_config("slow_task")
    max_duration = config.get("max_duration_seconds", 900)
    duration_seconds = min(duration_seconds, max_duration)
    tick_interval = max(1, tick_interval)

    started_wall = time.time()
    started_mono = time.monotonic()
    last_wall = started_wall
    last_mono = started_mono
    stalls = []
    ticks = 0

    while True:
        elapsed_mono = time.monotonic() - started_mono
        if elapsed_mono >= duration_seconds:
            break

        await asyncio.sleep(min(tick_interval, duration_seconds - elapsed_mono))

        now_wall = time.time()
        now_mono = time.monotonic()
        ticks += 1

        wall_delta = now_wall - last_wall
        mono_delta = now_mono - last_mono

        # If the sandbox was suspended (e.g. VM snapshot/pause), wall clock
        # jumps ahead while monotonic time may not (platform dependent), or
        # the tick arrives much later than requested.
        if abs(wall_delta - mono_delta) > 2 or wall_delta > tick_interval * 2:
            stalls.append(
                {
                    "tick": ticks,
                    "expected_s": tick_interval,
                    "wall_delta_s": round(wall_delta, 2),
                    "mono_delta_s": round(mono_delta, 2),
                    "at": datetime.now(timezone.utc).isoformat(),
                }
            )

        last_wall, last_mono = now_wall, now_mono

        if ctx is not None:
            await ctx.report_progress(
                progress=min(now_mono - started_mono, duration_seconds),
                total=duration_seconds,
                message=f"tick {ticks}",
            )

    return {
        "requested_seconds": duration_seconds,
        "actual_wall_seconds": round(time.time() - started_wall, 2),
        "actual_monotonic_seconds": round(time.monotonic() - started_mono, 2),
        "ticks": ticks,
        "stalls_detected": stalls,
        "suspended": len(stalls) > 0,
    }