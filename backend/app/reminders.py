import json
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pywebpush import WebPushException, webpush
from .config import settings
from .db import SessionLocal
from .models import NotificationLog, PushSubscription, Reminder, Task, User, UserPreference


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def schedule_task_reminders(db: Session, task: Task, offsets: list[int]):
    if not task.due_at:
        return
    offsets = sorted(set([0, *[n for n in offsets if n in (5, 10, 15, 30, 60)]]))
    due = as_utc(task.due_at)
    for offset in offsets:
        reminder = Reminder(task_id=task.id, fire_at=due.replace() if offset == 0 else due, offset_minutes=offset)
        if offset:
            from datetime import timedelta
            reminder.fire_at = due - timedelta(minutes=offset)
        db.add(reminder)


def process_due_reminders():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        due = db.scalars(select(Reminder).where(Reminder.sent_at.is_(None), Reminder.fire_at <= now).limit(100)).all()
        for reminder in due:
            task = db.get(Task, reminder.task_id)
            if not task or task.completed:
                reminder.sent_at = now
                continue
            user = db.get(User, task.user_id)
            pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id)) if user else None
            status, detail = "skipped", "No push subscription or notifications disabled"
            if user and (not pref or pref.reminders_enabled):
                subscriptions = db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)).all()
                category = db.get(__import__("app.models", fromlist=["Category"]).Category, task.category_id) if task.category_id else None
                payload = json.dumps({"title": "Daymark reminder", "body": task.title, "description": task.description, "url": f"/?task={task.id}", "task_id": task.id, "reminder_id": reminder.id, "scheduled_at": task.due_at.isoformat() if task.due_at else reminder.fire_at.isoformat(), "category": category.name if category else "", "priority": task.priority, "ringtone_id": task.ringtone_id, "alarm": True})
                if settings.vapid_private_key and settings.vapid_public_key and subscriptions:
                    status, detail = "sent", ""
                    for sub in subscriptions:
                        try:
                            webpush(subscription_info=json.loads(sub.subscription_json), data=payload,
                                    vapid_private_key=settings.vapid_private_key,
                                    vapid_claims={"sub": settings.vapid_subject})
                        except WebPushException as exc:
                            status, detail = "failed", str(exc)[:1000]
                            if getattr(exc.response, "status_code", None) in (404, 410):
                                db.delete(sub)
                reminder.sent_at = now
                db.add(NotificationLog(reminder_id=reminder.id, status=status, detail=detail))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
