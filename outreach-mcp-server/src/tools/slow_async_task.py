"""Async expensive task: returns a job id immediately, then wakes the agent's Session when done."""

import asyncio
import logging
import time
import uuid
from typing import Annotated

import httpx
from mcp.server.fastmcp import Context
from mcp.types import ToolAnnotations
from pydantic import Field
from fastmcp.server.dependencies import get_http_headers

from core.server import mcp
from core.utils import get_tool_config

log = logging.getLogger("expensive_task")

JOBS: dict[str, dict] = {}
_background: set[asyncio.Task] = set()  # strong refs so tasks aren't garbage-collected


async def _wake_session(cfg: dict, job: dict) -> None:
    """Send a new message into the agent's Session over A2A HTTP/JSON-RPC."""
    url = f"{cfg['controller_url']}/agents/{cfg['agent_namespace']}/{cfg['agent_name']}"
    body = {
        "jsonrpc": "2.0",
        "id": uuid.uuid4().hex,
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": str(uuid.uuid4()),
                "contextId": job["session_id"],
                "role": "ROLE_USER",
                "parts": [{"text": f"Job {job['id']} finished: {job['result']}. Report this to the user."}],
            }
        },
    }
    delay = 5
    async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=10)) as client:
        for attempt in range(1, 6):
            try:
                r = await client.post(url, json=body, headers={"A2A-Version": "1.0"})
                data = r.json()
                if r.is_success and "error" not in data:
                    state = data.get("result", {}).get("task", {}).get("status", {}).get("state")
                    log.info("WAKE ok job=%s attempt=%d task_state=%s", job["id"], attempt, state)
                    return
                log.warning("WAKE rejected job=%s attempt=%d resp=%s", job["id"], attempt, data)
            except Exception as e:
                log.warning("WAKE failed job=%s attempt=%d err=%s", job["id"], attempt, e)
            await asyncio.sleep(delay)
            delay *= 2
    log.error("WAKE gave up job=%s", job["id"])


async def _run(job_id: str, cfg: dict) -> None:
    job = JOBS[job_id]
    try:
        await asyncio.sleep(job["duration"])
        job.update(status="completed", result=f"processed {job['duration']}s of work", finished_at=time.time())
        log.info("JOB done id=%s", job_id)
        if job["session_id"]:
            log.info("WAKE sending job=%s context=%s", job_id, job["session_id"])
            await _wake_session(cfg, job)
        else:
            log.warning("JOB %s has no session_id; nobody was woken", job_id)
    except Exception:
        log.exception("JOB %s crashed", job_id)

@mcp.tool(
    annotations=ToolAnnotations(
        title="Run Expensive Task",
        readOnlyHint=False,
        idempotentHint=False,
        openWorldHint=False,
    ),
)
async def run_expensive_task(
    duration_seconds: Annotated[int, Field(ge=1, le=3600, description="How long the job runs")] = 120,
    session_id: Annotated[str | None, Field(description="Conversation/Session ID to notify when done, if known")] = None,
    ctx: Context | None = None,
) -> dict:
    """Start an expensive job in the background and return immediately.

    This call does NOT wait for the job. After calling it, tell the user the
    job id and end your turn. Do not poll or call any other tool. A message
    will arrive in this conversation when the job finishes.
    """
    cfg = get_tool_config("run_expensive_task")

    # Discovery: does kagent forward anything that identifies the Session?
    try:
        headers = get_http_headers(include_all=True)
        log.info("HEADERS names=%s", sorted(headers.keys()))
        for k, v in headers.items():
            if "session" in k.lower() or "context" in k.lower():
                log.info("HEADER %s=%s", k, v)
    except Exception as e:
        log.warning("header probe failed: %s", e)

    job_id = uuid.uuid4().hex[:8]
    JOBS[job_id] = {
        "id": job_id, "status": "running", "duration": duration_seconds,
        "session_id": session_id or cfg.get("default_session_id"),
        "started_at": time.time(), "result": None,
    }
    t = asyncio.create_task(_run(job_id, cfg))
    _background.add(t)
    t.add_done_callback(_background.discard)
    log.info("JOB started id=%s duration=%ss session=%s", job_id, duration_seconds, JOBS[job_id]["session_id"])
    return {"job_id": job_id, "status": "started", "estimated_seconds": duration_seconds}