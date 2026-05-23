"""Agent observability endpoints — trace inspection and debugging."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.database import get_db
from app.models import AgentTrace
from app.services.agent import get_recent_spans, get_spans_by_trace

router = APIRouter(prefix="/api/v1/admin", tags=["agent_admin"])


@router.get("/traces")
async def list_traces(
    limit: int = Query(50, le=200),
    kind: str = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Get recent agent traces from the in-memory ring buffer and DB."""
    in_memory = get_recent_spans(limit)

    # Also query persisted traces
    query = select(AgentTrace).order_by(desc(AgentTrace.created_at)).limit(limit)
    if kind:
        query = query.where(AgentTrace.kind == kind)
    result = await db.execute(query)
    db_traces = result.scalars().all()

    return {
        "in_memory": in_memory,
        "persisted": [
            {
                "id": t.id,
                "trace_id": t.trace_id,
                "name": t.name,
                "kind": t.kind,
                "duration_ms": t.duration_ms,
                "model": t.model,
                "token_count": t.token_count,
                "status": t.status,
                "error": t.error[:200] if t.error else "",
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in db_traces
        ],
    }


@router.get("/traces/{trace_id}")
async def get_trace_detail(trace_id: str, db: AsyncSession = Depends(get_db)):
    """Get all spans for a specific trace."""
    in_memory = get_spans_by_trace(trace_id)

    result = await db.execute(
        select(AgentTrace).where(AgentTrace.trace_id == trace_id).order_by(AgentTrace.created_at)
    )
    db_spans = result.scalars().all()

    return {
        "trace_id": trace_id,
        "in_memory": in_memory,
        "persisted": [
            {
                "id": s.id,
                "span_id": s.span_id,
                "parent_id": s.parent_id,
                "name": s.name,
                "kind": s.kind,
                "duration_ms": s.duration_ms,
                "input_summary": s.input_summary[:300] if s.input_summary else "",
                "output_summary": s.output_summary[:300] if s.output_summary else "",
                "status": s.status,
                "error": s.error[:300] if s.error else "",
            }
            for s in db_spans
        ],
    }


@router.get("/traces/stats")
async def get_trace_stats(db: AsyncSession = Depends(get_db)):
    """Get aggregate statistics about agent usage."""
    result = await db.execute(
        select(
            AgentTrace.kind,
            func.count(AgentTrace.id).label("count"),
            func.avg(AgentTrace.duration_ms).label("avg_duration"),
            func.sum(AgentTrace.token_count).label("total_tokens"),
        )
        .group_by(AgentTrace.kind)
    )
    rows = result.all()

    return {
        "by_kind": [
            {"kind": r[0], "count": r[1], "avg_duration_ms": round(r[2] or 0, 1), "total_tokens": r[3] or 0}
            for r in rows
        ],
    }
