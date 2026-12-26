import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, validator

from backend.models import TrackingStatus


TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def validate_time(value: Optional[str]) -> Optional[str]:
    if value is not None and not TIME_PATTERN.match(value):
        raise ValueError("Time must use HH:MM format")
    return value


class TelegramLoginRequest(BaseModel):
    telegram_id: int = Field(..., gt=0)
    telegram_username: Optional[str] = None


class PasswordRegisterRequest(TelegramLoginRequest):
    password: str = Field(..., min_length=8, max_length=128)


class PasswordLoginRequest(BaseModel):
    telegram_id: int = Field(..., gt=0)
    password: str = Field(..., min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class HabitCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    scheduled_time: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None

    _validate_scheduled_time = validator(
        "scheduled_time", allow_reuse=True
    )(validate_time)
    _validate_start_time = validator(
        "start_time", allow_reuse=True
    )(validate_time)
    _validate_end_time = validator(
        "end_time", allow_reuse=True
    )(validate_time)

    @validator("name")
    def validate_habit_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Habit name cannot be empty")
        return name


class HabitUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    scheduled_time: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    is_active: Optional[bool] = None

    _validate_scheduled_time = validator(
        "scheduled_time", allow_reuse=True
    )(validate_time)
    _validate_start_time = validator(
        "start_time", allow_reuse=True
    )(validate_time)
    _validate_end_time = validator(
        "end_time", allow_reuse=True
    )(validate_time)


class HabitResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    scheduled_time: Optional[str]
    start_time: Optional[str]
    end_time: Optional[str]
    completion_count: int
    is_active: bool

    class Config:
        orm_mode = True


class TrackingResponse(BaseModel):
    id: int
    habit_id: int
    tracking_date: date
    status: TrackingStatus
    completion_count: int = 0

    class Config:
        orm_mode = True


class NotificationSettingsRequest(BaseModel):
    notification_time: str

    _validate_notification_time = validator(
        "notification_time", allow_reuse=True
    )(validate_time)


class CompletionGoalSettingsRequest(BaseModel):
    completion_goal: int = Field(..., ge=1, le=365)
