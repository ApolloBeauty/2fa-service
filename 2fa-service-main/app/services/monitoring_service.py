from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text
from app.db.models import AuthLog


async def get_stats(db: AsyncSession) -> dict:
    now = datetime.utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_today = await db.scalar(
        select(func.count(AuthLog.id)).where(AuthLog.created_at >= today)
    ) or 0

    success_today = await db.scalar(
        select(func.count(AuthLog.id)).where(and_(
            AuthLog.created_at >= today,
            AuthLog.event_type == "validate",
            AuthLog.success == True,
        ))
    ) or 0

    failed_today = await db.scalar(
        select(func.count(AuthLog.id)).where(and_(
            AuthLog.created_at >= today,
            AuthLog.event_type == "validate",
            AuthLog.success == False,
        ))
    ) or 0

    total_all = await db.scalar(select(func.count(AuthLog.id))) or 0

    result = await db.execute(text("""
        SELECT
            DATE(created_at)::text AS day,
            COUNT(*) AS total,
            SUM(CASE WHEN success = true  AND event_type = 'validate' THEN 1 ELSE 0 END) AS successes,
            SUM(CASE WHEN success = false AND event_type = 'validate' THEN 1 ELSE 0 END) AS failures
        FROM auth_logs
        WHERE created_at >= NOW() - INTERVAL '7 days'
        GROUP BY DATE(created_at)
        ORDER BY DATE(created_at)
    """))
    daily = [
        {"date": r[0], "total": r[1], "successes": int(r[2] or 0), "failures": int(r[3] or 0)}
        for r in result
    ]

    return {
        "total_today": total_today,
        "success_today": success_today,
        "failed_today": failed_today,
        "total_all": total_all,
        "success_rate": round(
            success_today / max(success_today + failed_today, 1) * 100, 1
        ),
        "daily": daily,
    }


async def get_anomalies(db: AsyncSession) -> list[dict]:
    """Обнаружение подозрительной активности за последний час."""
    window = datetime.utcnow() - timedelta(hours=1)
    anomalies: list[dict] = []

    rows = await db.execute(
        select(AuthLog.username, func.count(AuthLog.id).label("cnt"))
        .where(and_(
            AuthLog.created_at >= window,
            AuthLog.event_type == "validate",
            AuthLog.success == False,
        ))
        .group_by(AuthLog.username)
        .having(func.count(AuthLog.id) >= 5)
        .order_by(func.count(AuthLog.id).desc())
    )
    for row in rows:
        anomalies.append({
            "type": "multiple_failures_user",
            "target": row.username,
            "count": row.cnt,
            "description": f"Пользователь «{row.username}»: {row.cnt} неудачных попыток за последний час",
        })

    rows_ip = await db.execute(
        select(AuthLog.ip_address, func.count(AuthLog.id).label("cnt"))
        .where(and_(
            AuthLog.created_at >= window,
            AuthLog.event_type == "validate",
            AuthLog.success == False,
            AuthLog.ip_address.isnot(None),
        ))
        .group_by(AuthLog.ip_address)
        .having(func.count(AuthLog.id) >= 10)
        .order_by(func.count(AuthLog.id).desc())
    )
    for row in rows_ip:
        anomalies.append({
            "type": "suspicious_ip",
            "target": row.ip_address,
            "count": row.cnt,
            "description": f"Подозрительный IP {row.ip_address}: {row.cnt} неудачных попыток за последний час",
        })

    return anomalies
