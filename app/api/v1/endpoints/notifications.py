import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.core.security import get_current_user_id, resolve_patient_id
from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationResponse

router = APIRouter()


@router.get("", response_model=List[NotificationResponse])
async def get_notifications(
    hospitalId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    """Returns real notifications from PostgreSQL scoped to patient or hospital staff."""
    user_res = await db.execute(select(User).where(User.id == current_user_id))
    user = user_res.scalar_one_or_none()

    stmt = select(Notification).order_by(Notification.created_at.desc()).limit(100)
    if user and user.role.lower() != "patient":
        eff_hosp = hospitalId or user.hospital_id
        if eff_hosp:
            stmt = stmt.where(or_(Notification.hospital_id == eff_hosp, Notification.hospital_id.is_(None)))
    else:
        pat_id = await resolve_patient_id(current_user_id, db)
        stmt = stmt.where(Notification.patient_id == pat_id)

    result = await db.execute(stmt)
    notifications = result.scalars().all()
    return [NotificationResponse.model_validate(n) for n in notifications]


@router.post("", response_model=NotificationResponse)
async def create_notification(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
):
    """Creates a notification row in PostgreSQL."""
    notif = Notification(
        id=f"notif_{uuid.uuid4().hex[:8]}",
        patient_id=payload.get("patientId"),
        hospital_id=payload.get("hospitalId"),
        title=payload.get("title", "Hospital Alert"),
        body=payload.get("body", ""),
        is_read=False,
        category=payload.get("category", "appointment"),
        priority=payload.get("priority", "Info"),
        action_route=payload.get("actionRoute"),
        related_id=payload.get("relatedId"),
    )
    db.add(notif)
    await db.commit()
    await db.refresh(notif)
    return NotificationResponse.model_validate(notif)


@router.put("/read-all")
async def mark_all_as_read(
    hospitalId: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    """Marks all notifications as read for current user/hospital in PostgreSQL."""
    user_res = await db.execute(select(User).where(User.id == current_user_id))
    user = user_res.scalar_one_or_none()

    if user and user.role.lower() != "patient":
        eff_hosp = hospitalId or user.hospital_id
        if eff_hosp:
            await db.execute(
                update(Notification)
                .where(or_(Notification.hospital_id == eff_hosp, Notification.hospital_id.is_(None)))
                .values(is_read=True)
            )
        else:
            await db.execute(update(Notification).values(is_read=True))
    else:
        pat_id = await resolve_patient_id(current_user_id, db)
        await db.execute(
            update(Notification).where(Notification.patient_id == pat_id).values(is_read=True)
        )

    await db.commit()
    return {"success": True}


@router.put("/{notification_id}/read")
async def mark_as_read(
    notification_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Marks single notification as read in PostgreSQL."""
    stmt = select(Notification).where(Notification.id == notification_id)
    result = await db.execute(stmt)
    notif = result.scalar_one_or_none()
    if notif:
        notif.is_read = True
        await db.commit()
    return {"success": True}
