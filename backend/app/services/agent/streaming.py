"""SSE streaming utilities for agent progress and token streaming."""

from __future__ import annotations
import json
import asyncio
from typing import AsyncIterator, Callable, Awaitable


async def sse_event(event: str, data: dict | str) -> str:
    """Format a single SSE event."""
    payload = json.dumps(data, ensure_ascii=False) if isinstance(data, dict) else data
    return f"event: {event}\ndata: {payload}\n\n"


async def stream_agent_run(
    agent_run: Callable[[], Awaitable[str]],
    progress_events: AsyncIterator[dict] | None = None,
) -> AsyncIterator[str]:
    """Stream an agent run as SSE events.

    Usage in FastAPI:
        return StreamingResponse(
            stream_agent_run(lambda: agent.run(task)),
            media_type="text/event-stream",
        )
    """
    yield await sse_event("start", {"status": "agent_started"})

    try:
        result = await agent_run()
        yield await sse_event("done", {"result": result[:5000]})
    except Exception as e:
        yield await sse_event("error", {"error": str(e)})


async def progress_stream(
    total_steps: int,
    step_fn: Callable[[int], Awaitable[dict]],
    delay: float = 0,
) -> AsyncIterator[str]:
    """Execute steps with progress SSE events.

    Yields: event: progress ... event: step_result ... event: done
    """
    yield await sse_event("start", {"total_steps": total_steps})

    for i in range(total_steps):
        yield await sse_event("progress", {"current": i + 1, "total": total_steps})

        try:
            step_result = await step_fn(i)
            yield await sse_event("step_result", {"step": i + 1, "data": step_result})
        except Exception as e:
            yield await sse_event("step_error", {"step": i + 1, "error": str(e)})

        if delay > 0:
            await asyncio.sleep(delay)

    yield await sse_event("done", {"status": "all_steps_complete"})


async def token_stream(
    messages: list[dict],
    llm_client,
    model: str = "deepseek-chat",
    temperature: float = 0.3,
    max_tokens: int = 2000,
) -> AsyncIterator[str]:
    """Stream individual LLM tokens as SSE events."""
    try:
        stream = await llm_client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )

        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                token = chunk.choices[0].delta.content
                yield await sse_event("token", {"text": token})

        yield await sse_event("done", {"status": "stream_complete"})
    except Exception as e:
        yield await sse_event("error", {"error": str(e)})
