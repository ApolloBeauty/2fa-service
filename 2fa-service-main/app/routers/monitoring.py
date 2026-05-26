from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, desc

from app.dependencies import get_db
from app.db.models import AuthLog
from app.services import monitoring_service

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


@router.get("/stats")
async def get_stats(db: AsyncSession = Depends(get_db)):
    return await monitoring_service.get_stats(db)


@router.get("/anomalies")
async def get_anomalies(db: AsyncSession = Depends(get_db)):
    return await monitoring_service.get_anomalies(db)


@router.get("/logs")
async def get_logs(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    username: str | None = Query(None),
    success: bool | None = Query(None),
    event_type: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * limit
    base_q = select(AuthLog)
    count_q = select(func.count(AuthLog.id))

    filters = []
    if username:
        filters.append(AuthLog.username == username)
    if success is not None:
        filters.append(AuthLog.success == success)
    if event_type:
        filters.append(AuthLog.event_type == event_type)

    if filters:
        base_q = base_q.where(and_(*filters))
        count_q = count_q.where(and_(*filters))

    total = await db.scalar(count_q) or 0
    result = await db.execute(
        base_q.order_by(desc(AuthLog.created_at)).offset(offset).limit(limit)
    )
    logs = result.scalars().all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "logs": [
            {
                "id": l.id,
                "username": l.username,
                "event_type": l.event_type,
                "success": l.success,
                "reason": l.reason,
                "ip_address": l.ip_address,
                "created_at": l.created_at,
            }
            for l in logs
        ],
    }
