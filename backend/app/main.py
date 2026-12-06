import json
import os
import shutil
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from fastapi.responses import FileResponse
from .auth import current_user, hash_password, issue_token, verify_password
from .config import settings
from .db import Base, engine, get_db, ensure_compatible_schema
from .models import Category, FocusSession, Habit, HabitCompletion, PushSubscription, Reminder, Ringtone, Task, TaskCompletionEvent, User, UserPreference
from .reminders import as_utc, schedule_task_reminders
from .schemas import CategoryIn, Login, PreferenceIn, TaskIn, TaskOut, UserCreate

Base.metadata.create_all(bind=engine)
ensure_compatible_schema()
app = FastAPI(title="Daymark API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
DEFAULT_CATEGORIES = ["College", "DSA", "Python", "Data Science", "Machine Learning", "Deep Learning", "AI Projects", "Personal", "Health and Fitness", "Communication and English", "Other"]
BUILTIN_RINGTONES = [
    {"id": "gentle-chime", "name": "Gentle chime", "kind": "gentle", "pattern": "chime"},
    {"id": "soft-bells", "name": "Soft bells", "kind": "gentle", "pattern": "bells"},
    {"id": "classic-alarm", "name": "Classic alarm", "kind": "traditional", "pattern": "alarm"},
    {"id": "rising-alarm", "name": "Rising alarm", "kind": "traditional", "pattern": "rising"},
    {"id": "digital-pulse", "name": "Digital pulse", "kind": "digital", "pattern": "pulse"},
    {"id": "double-tone", "name": "Double tone", "kind": "digital", "pattern": "double"},
]
UPLOAD_DIR = Path(__file__).resolve().parents[1] / "uploads"


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register")
def register(data: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(409, "Email already registered")
    user = User(email=data.email.lower(), password_hash=hash_password(data.password))
    db.add(user); db.flush()
    db.add(UserPreference(user_id=user.id))
    for name in DEFAULT_CATEGORIES:
        db.add(Category(user_id=user.id, name=name))
    db.commit()
    return {"access_token": issue_token(user), "token_type": "bearer", "email": user.email}


@app.post("/api/auth/login")
def login(data: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    return {"access_token": issue_token(user), "token_type": "bearer", "email": user.email}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "timezone": user.timezone}


@app.get("/api/tasks", response_model=list[TaskOut])
def list_tasks(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Task).where(Task.user_id == user.id).order_by(Task.due_at.is_(None), Task.due_at, Task.id.desc())).all()


@app.post("/api/tasks", response_model=TaskOut)
def create_task(data: TaskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if data.priority not in ("low", "medium", "high", "urgent"):
        raise HTTPException(422, "Invalid priority")
    if data.category_id and not db.scalar(select(Category).where(Category.id == data.category_id, Category.user_id == user.id)):
        raise HTTPException(404, "Category not found")
    validate_ringtone(data.ringtone_id, user, db)
    task = Task(user_id=user.id, **data.model_dump(exclude={"reminder_offsets"}))
    db.add(task); db.flush()
    schedule_task_reminders(db, task, data.reminder_offsets)
    db.commit(); db.refresh(task)
    return task


@app.patch("/api/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, data: TaskIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if not task:
        raise HTTPException(404, "Task not found")
    validate_ringtone(data.ringtone_id, user, db)
    for key, value in data.model_dump(exclude={"reminder_offsets"}).items(): setattr(task, key, value)
    db.query(Reminder).filter(Reminder.task_id == task.id, Reminder.sent_at.is_(None)).delete()
    schedule_task_reminders(db, task, data.reminder_offsets)
    db.commit(); db.refresh(task)
    return task


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if not task: raise HTTPException(404, "Task not found")
    db.delete(task); db.commit()
    return {"ok": True}


@app.post("/api/tasks/{task_id}/complete", response_model=TaskOut)
def complete_task(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if not task: raise HTTPException(404, "Task not found")
    task.completed = not task.completed
    now = datetime.now(timezone.utc)
    task.completed_at = now if task.completed else None
    db.add(TaskCompletionEvent(task_id=task.id, user_id=user.id, completed=task.completed, happened_at=now))
    if task.completed and task.recurrence and task.due_at:
        from calendar import monthrange
        from datetime import timedelta
        due = as_utc(task.due_at)
        if task.recurrence == "daily": due += timedelta(days=1)
        elif task.recurrence == "weekly": due += timedelta(weeks=1)
        elif task.recurrence == "monthly":
            month = due.month % 12 + 1
            year = due.year + (1 if due.month == 12 else 0)
            due = due.replace(year=year, month=month, day=min(due.day, monthrange(year, month)[1]))
        next_task = Task(user_id=task.user_id, category_id=task.category_id, title=task.title, description=task.description, notes=task.notes, due_at=due, priority=task.priority, recurrence=task.recurrence, ringtone_id=task.ringtone_id)
        db.add(next_task); db.flush()
        offsets = db.scalars(select(Reminder.offset_minutes).where(Reminder.task_id == task.id)).all()
        schedule_task_reminders(db, next_task, [n for n in offsets if n > 0])
    db.commit(); db.refresh(task)
    return task


@app.post("/api/tasks/{task_id}/snooze")
def snooze(task_id: int, minutes: int = 10, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if minutes not in (5, 10, 15, 30): raise HTTPException(422, "Snooze must be 5, 10, 15, or 30 minutes")
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if not task: raise HTTPException(404, "Task not found")
    reminder = Reminder(task_id=task.id, fire_at=datetime.now(timezone.utc).replace(microsecond=0), offset_minutes=-minutes)
    from datetime import timedelta
    reminder.fire_at += timedelta(minutes=minutes)
    db.add(reminder); db.commit()
    return {"ok": True}


def validate_ringtone(ringtone_id: str | None, user: User, db: Session):
    if ringtone_id is None or ringtone_id in {r["id"] for r in BUILTIN_RINGTONES}:
        return
    if not db.scalar(select(Ringtone).where(Ringtone.id == ringtone_id, Ringtone.user_id == user.id)):
        raise HTTPException(404, "Ringtone not found")


@app.get("/api/categories")
def categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Category).where(Category.user_id == user.id).order_by(Category.name)).all()


@app.post("/api/categories")
def add_category(data: CategoryIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = Category(user_id=user.id, **data.model_dump()); db.add(row); db.commit(); db.refresh(row); return row


@app.get("/api/preferences")
def preferences(user: User = Depends(current_user), db: Session = Depends(get_db)):
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    return {"timezone": user.timezone, "reminders_enabled": pref.reminders_enabled if pref else True, "advance_minutes": [int(x) for x in pref.advance_minutes.split(",") if x] if pref else [], "default_ringtone_id": pref.default_ringtone_id if pref else "gentle-chime", "sound_enabled": pref.sound_enabled if pref else True, "sound_volume": pref.sound_volume if pref else 65, "ring_duration_seconds": pref.ring_duration_seconds if pref else 120}


@app.put("/api/preferences")
def set_preferences(data: PreferenceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try: ZoneInfo(data.timezone)
    except ZoneInfoNotFoundError: raise HTTPException(422, "Unknown timezone")
    if any(n not in (5, 10, 15, 30, 60) for n in data.advance_minutes): raise HTTPException(422, "Unsupported reminder offset")
    validate_ringtone(data.default_ringtone_id, user, db)
    user.timezone = data.timezone
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    if not pref: pref = UserPreference(user_id=user.id); db.add(pref)
    pref.reminders_enabled = data.reminders_enabled
    pref.advance_minutes = ",".join(map(str, sorted(set(data.advance_minutes))))
    pref.default_ringtone_id = data.default_ringtone_id
    pref.sound_enabled = data.sound_enabled
    pref.sound_volume = data.sound_volume
    pref.ring_duration_seconds = data.ring_duration_seconds
    db.commit(); return {"ok": True}


@app.get("/api/push/public-key")
def push_key(): return {"public_key": settings.vapid_public_key}


@app.post("/api/push/subscribe")
def subscribe(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    endpoint = payload.get("endpoint")
    if not endpoint or not payload.get("keys"): raise HTTPException(422, "Invalid subscription")
    existing = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == endpoint))
    if existing:
        if existing.user_id != user.id: raise HTTPException(409, "Subscription already belongs to another account")
        existing.subscription_json = json.dumps(payload)
    else: db.add(PushSubscription(user_id=user.id, endpoint=endpoint, subscription_json=json.dumps(payload)))
    db.commit(); return {"ok": True}


@app.delete("/api/push/subscribe")
def unsubscribe(endpoint: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(PushSubscription).filter(PushSubscription.user_id == user.id, PushSubscription.endpoint == endpoint).delete(); db.commit(); return {"ok": True}


@app.get("/api/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Task).where(Task.user_id == user.id)).all()
    now = datetime.now(timezone.utc)
    tz = ZoneInfo(user.timezone)
    local_today = now.astimezone(tz).date()
    total = len(rows)
    complete = sum(1 for t in rows if t.completed)
    def period(start, end):
        included = [t for t in rows if t.due_at and start <= as_utc(t.due_at).astimezone(tz).date() < end]
        done = sum(1 for t in included if t.completed)
        return {"total": len(included), "completed": done, "pending": len(included)-done, "percentage": round(done*100/len(included)) if included else 0}
    week_start = local_today - timedelta(days=local_today.weekday())
    month_start = local_today.replace(day=1)
    month_end = (month_start.replace(day=28)+timedelta(days=4)).replace(day=1)
    return {"total": total, "completed": complete, "pending": total-complete, "overdue": sum(1 for t in rows if not t.completed and t.due_at and as_utc(t.due_at) < now), "completion_percentage": round(complete*100/total) if total else 0, "daily": period(local_today, local_today+timedelta(days=1)), "weekly": period(week_start, week_start+timedelta(days=7)), "monthly": period(month_start, month_end)}


@app.get("/api/tasks/completion-history")
def completion_history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(TaskCompletionEvent, Task.title).join(Task, Task.id == TaskCompletionEvent.task_id).where(TaskCompletionEvent.user_id == user.id).order_by(TaskCompletionEvent.happened_at.desc()).limit(200)).all()
    return [{"id": event.id, "task_id": event.task_id, "title": title, "completed": event.completed, "happened_at": event.happened_at} for event, title in rows]


@app.get("/api/ringtones")
def list_ringtones(user: User = Depends(current_user), db: Session = Depends(get_db)):
    custom = db.scalars(select(Ringtone).where(Ringtone.user_id == user.id).order_by(Ringtone.name)).all()
    return {"built_in": BUILTIN_RINGTONES, "custom": [{"id": r.id, "name": r.name, "kind": "custom", "mime_type": r.mime_type} for r in custom]}


@app.post("/api/ringtones")
async def upload_ringtone(file: UploadFile = File(...), name: str = Form(""), user: User = Depends(current_user), db: Session = Depends(get_db)):
    allowed = {"audio/mpeg", "audio/mp4", "audio/ogg", "audio/wav", "audio/webm", "audio/x-wav"}
    if file.content_type not in allowed:
        raise HTTPException(415, "Upload an MP3, M4A, OGG, WAV, or WebM audio file")
    raw = await file.read(10_000_001)
    if not raw or len(raw) > 10_000_000:
        raise HTTPException(413, "Audio files must be smaller than 10 MB")
    tone_id = "custom-" + uuid.uuid4().hex
    safe_suffix = Path(file.filename or "tone.audio").suffix.lower()[:8]
    directory = UPLOAD_DIR / str(user.id)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{tone_id}{safe_suffix}"
    path.write_bytes(raw)
    row = Ringtone(id=tone_id, user_id=user.id, name=(name.strip() or Path(file.filename or "My ringtone").stem)[:100], storage_path=str(path), mime_type=file.content_type)
    db.add(row); db.commit()
    return {"id": row.id, "name": row.name, "kind": "custom", "mime_type": row.mime_type}


@app.get("/api/ringtones/{tone_id}/audio")
def ringtone_audio(tone_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Ringtone).where(Ringtone.id == tone_id, Ringtone.user_id == user.id))
    if not row or not Path(row.storage_path).is_file():
        raise HTTPException(404, "Ringtone not found")
    return FileResponse(row.storage_path, media_type=row.mime_type, filename=Path(row.storage_path).name)


@app.delete("/api/ringtones/{tone_id}")
def delete_ringtone(tone_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Ringtone).where(Ringtone.id == tone_id, Ringtone.user_id == user.id))
    if not row: raise HTTPException(404, "Ringtone not found")
    if db.scalar(select(Task.id).where(Task.user_id == user.id, Task.ringtone_id == tone_id).limit(1)):
        raise HTTPException(409, "This ringtone is assigned to a task")
    if row.storage_path and Path(row.storage_path).is_file(): Path(row.storage_path).unlink()
    db.delete(row); db.commit()
    return {"ok": True}


@app.get("/api/analytics/weekly")
def weekly_analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo(user.timezone)).date()
    start = today - timedelta(days=today.weekday())
    rows = db.scalars(select(Task).where(Task.user_id == user.id, Task.completed.is_(True), Task.completed_at.is_not(None))).all()
    counts = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        count = sum(1 for task in rows if task.completed_at and as_utc(task.completed_at).astimezone(ZoneInfo(user.timezone)).date() == day)
        counts.append({"day": day.strftime("%a")[0], "count": count, "date": day.isoformat()})
    return counts


@app.get("/api/habits")
def habits(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Habit).where(Habit.user_id == user.id)).all()


@app.post("/api/habits")
def add_habit(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    title = str(payload.get("title", "")).strip()
    if not title: raise HTTPException(422, "Habit title is required")
    row = Habit(user_id=user.id, title=title[:160]); db.add(row); db.commit(); db.refresh(row); return row


@app.post("/api/habits/{habit_id}/complete")
def complete_habit(habit_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    habit = db.scalar(select(Habit).where(Habit.id == habit_id, Habit.user_id == user.id))
    if not habit: raise HTTPException(404, "Habit not found")
    today = datetime.now().date().isoformat()
    existing = db.scalar(select(HabitCompletion).where(HabitCompletion.habit_id == habit.id, HabitCompletion.completed_on == today))
    if existing: db.delete(existing)
    else: db.add(HabitCompletion(habit_id=habit.id, completed_on=today))
    db.commit(); return {"completed": existing is None}


@app.post("/api/focus-sessions")
def focus_session(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    minutes = int(payload.get("duration_minutes", 25))
    if minutes not in (5, 15, 25): raise HTTPException(422, "Use 5, 15, or 25 minute sessions")
    row = FocusSession(user_id=user.id, task_id=payload.get("task_id"), duration_minutes=minutes, kind=payload.get("kind", "focus")); db.add(row); db.commit(); return {"ok": True}
