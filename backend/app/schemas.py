from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Login(UserCreate):
    pass


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    notes: str = ""
    due_at: datetime | None = None
    deadline_at: datetime | None = None
    priority: str = "medium"
    category_id: int | None = None
    recurrence: str | None = None
    reminder_offsets: list[int] = []
    ringtone_id: str | None = None

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value):
        if value not in ("low", "medium", "high", "urgent"):
            raise ValueError("Priority must be low, medium, high, or urgent")
        return value

    @field_validator("recurrence")
    @classmethod
    def valid_recurrence(cls, value):
        if value not in (None, "daily", "weekly", "monthly"):
            raise ValueError("Unsupported recurrence")
        return value

    @field_validator("reminder_offsets")
    @classmethod
    def valid_offsets(cls, value):
        if any(n not in (5, 10, 15, 30, 60) for n in value):
            raise ValueError("Unsupported reminder offset")
        return sorted(set(value))


class TaskOut(BaseModel):
    id: int
    title: str
    description: str
    notes: str
    due_at: datetime | None
    deadline_at: datetime | None
    priority: str
    category_id: int | None
    recurrence: str | None
    completed: bool
    completed_at: datetime | None
    ringtone_id: str | None = None
    model_config = ConfigDict(from_attributes=True)


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = "#64748b"


class PreferenceIn(BaseModel):
    timezone: str = "Asia/Kathmandu"
    reminders_enabled: bool = True
    advance_minutes: list[int] = []
    default_ringtone_id: str = "gentle-chime"
    sound_enabled: bool = True
    sound_volume: int = Field(default=65, ge=0, le=100)
    ring_duration_seconds: int = Field(default=120, ge=10, le=600)

