from datetime import date, datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    status,
)
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.database import Base, engine, get_database_session
from backend.models import Habit, HabitTracking, TrackingStatus, User
from backend.schemas import (
    HabitCreateRequest,
    HabitResponse,
    HabitUpdateRequest,
    CompletionGoalSettingsRequest,
    PasswordLoginRequest,
    PasswordRegisterRequest,
    TelegramLoginRequest,
    TokenResponse,
    TrackingResponse,
    NotificationSettingsRequest,
)
from backend.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from backend.settings import settings

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Habit Tracking API", version="1.0.0")
scheduler = AsyncIOScheduler(timezone=settings.timezone)


def get_local_today() -> date:
    timezone = ZoneInfo(settings.timezone)
    return datetime.now(timezone).date()


def is_notification_due(
    notification_time: Optional[str],
    last_notification_at: Optional[datetime],
    local_datetime: datetime,
    repeat_interval: int,
) -> bool:
    if notification_time is None:
        return False
    try:
        hour_text, minute_text = notification_time.split(":")
        scheduled_minute = int(hour_text) * 60 + int(minute_text)
    except (ValueError, AttributeError):
        return False
    current_minute = local_datetime.hour * 60 + local_datetime.minute
    elapsed_minutes = current_minute - scheduled_minute
    if elapsed_minutes < 0:
        return False
    repeat_interval = max(1, repeat_interval)
    if last_notification_at is None:
        return elapsed_minutes <= repeat_interval

    if last_notification_at.tzinfo is None:
        last_notification_at = last_notification_at.replace(
            tzinfo=local_datetime.tzinfo
        )
    elapsed_since_notification = int(
        (local_datetime - last_notification_at).total_seconds()
        // 60
    )
    if elapsed_since_notification < repeat_interval:
        return False

    return elapsed_minutes % repeat_interval == 0


def get_authenticated_user(
    authorization: Optional[str] = Header(default=None),
    database: Session = Depends(get_database_session),
) -> User:
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    token = authorization.removeprefix("Bearer ").strip()
    try:
        telegram_id = decode_access_token(token)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from error
    user = (
        database.query(User)
        .filter(User.telegram_id == telegram_id)
        .first()
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    return user


def require_bot_secret(
    x_bot_secret: Optional[str] = Header(default=None),
) -> None:
    if x_bot_secret != settings.bot_api_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bot secret",
        )


def find_user_or_create(
    database: Session,
    payload: TelegramLoginRequest,
) -> User:
    user = (
        database.query(User)
        .filter(User.telegram_id == payload.telegram_id)
        .first()
    )
    if user is None:
        user = User(
            telegram_id=payload.telegram_id,
            telegram_username=payload.telegram_username,
        )
        database.add(user)
        database.commit()
        database.refresh(user)
    elif payload.telegram_username:
        user.telegram_username = payload.telegram_username
        database.commit()
    return user


@app.get("/health")
def get_health_status() -> dict:
    return {"status": "ok"}


@app.post("/auth/telegram", response_model=TokenResponse)
def login_telegram_bot(
    payload: TelegramLoginRequest,
    database: Session = Depends(get_database_session),
    _: None = Depends(require_bot_secret),
):
    user = find_user_or_create(database, payload)
    return {
        "access_token": create_access_token(user.telegram_id),
        "token_type": "bearer",
    }


@app.post("/auth/register", response_model=TokenResponse)
def register_password_user(
    payload: PasswordRegisterRequest,
    database: Session = Depends(get_database_session),
):
    existing_user = (
        database.query(User)
        .filter(User.telegram_id == payload.telegram_id)
        .first()
    )
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User already exists",
        )
    user = User(
        telegram_id=payload.telegram_id,
        telegram_username=payload.telegram_username,
        password_hash=hash_password(payload.password),
    )
    database.add(user)
    database.commit()
    database.refresh(user)
    return {
        "access_token": create_access_token(user.telegram_id),
        "token_type": "bearer",
    }


@app.post("/auth/login", response_model=TokenResponse)
def login_password_user(
    payload: PasswordLoginRequest,
    database: Session = Depends(get_database_session),
):
    user = (
        database.query(User)
        .filter(User.telegram_id == payload.telegram_id)
        .first()
    )
    if (
        user is None
        or user.password_hash is None
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    return {
        "access_token": create_access_token(user.telegram_id),
        "token_type": "bearer",
    }


@app.post(
    "/habits",
    response_model=HabitResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_habit(
    payload: HabitCreateRequest,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    habit = Habit(
        user_id=user.id,
        name=payload.name,
        description=payload.description,
        scheduled_time=payload.scheduled_time,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    database.add(habit)
    database.commit()
    database.refresh(habit)
    tracking_record = HabitTracking(
        habit_id=habit.id,
        tracking_date=get_local_today(),
        status=TrackingStatus.pending,
    )
    database.add(tracking_record)
    database.commit()
    return habit


@app.get("/habits", response_model=list[HabitResponse])
def list_habits(
    active_only: bool = True,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    query = database.query(Habit).filter(Habit.user_id == user.id)
    if active_only:
        query = query.filter(Habit.is_active.is_(True))
    return query.order_by(Habit.id).all()


@app.get("/habits/{habit_id}", response_model=HabitResponse)
def get_habit(
    habit_id: int,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    return find_habit_or_raise(database, user, habit_id)


def find_habit_or_raise(
    database: Session,
    user: User,
    habit_id: int,
) -> Habit:
    habit = (
        database.query(Habit)
        .filter(Habit.id == habit_id, Habit.user_id == user.id)
        .first()
    )
    if habit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Habit not found",
        )
    return habit


@app.put("/habits/completion-goal")
def update_completion_goal(
    payload: CompletionGoalSettingsRequest,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    user.completion_goal = payload.completion_goal
    for habit in user.habits:
        if habit.completion_count >= user.completion_goal:
            habit.is_active = False
    database.commit()
    return {"completion_goal": user.completion_goal}


@app.patch("/habits/{habit_id}", response_model=HabitResponse)
@app.put("/habits/{habit_id}", response_model=HabitResponse)
def update_habit(
    habit_id: int,
    payload: HabitUpdateRequest,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    habit = find_habit_or_raise(database, user, habit_id)
    for field_name, value in payload.dict(exclude_unset=True).items():
        setattr(habit, field_name, value)
    database.commit()
    database.refresh(habit)
    return habit


@app.delete("/habits/{habit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_habit(
    habit_id: int,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    habit = find_habit_or_raise(database, user, habit_id)
    database.delete(habit)
    database.commit()


@app.post("/habits/{habit_id}/tracking", response_model=TrackingResponse)
def track_habit(
    habit_id: int,
    completed: bool,
    tracking_date: Optional[date] = None,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    habit = find_habit_or_raise(database, user, habit_id)
    selected_date = tracking_date or get_local_today()
    record = (
        database.query(HabitTracking)
        .filter(
            HabitTracking.habit_id == habit.id,
            HabitTracking.tracking_date == selected_date,
        )
        .first()
    )
    if record is None:
        record = HabitTracking(
            habit_id=habit.id,
            tracking_date=selected_date,
        )
        database.add(record)
    previous_status = record.status
    record.status = (
        TrackingStatus.completed
        if completed
        else TrackingStatus.missed
    )
    if completed and previous_status != TrackingStatus.completed:
        habit.completion_count += 1
        if habit.completion_count >= user.completion_goal:
            habit.is_active = False
    elif not completed and previous_status == TrackingStatus.completed:
        habit.completion_count = max(0, habit.completion_count - 1)
        habit.is_active = True
    database.commit()
    database.refresh(record)
    return {
        "id": record.id,
        "habit_id": record.habit_id,
        "tracking_date": record.tracking_date,
        "status": record.status,
        "completion_count": habit.completion_count,
    }


@app.get("/tracking/today", response_model=list[TrackingResponse])
def list_today_tracking(
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    records = (
        database.query(HabitTracking)
        .join(Habit)
        .filter(
            Habit.user_id == user.id,
            HabitTracking.tracking_date == get_local_today(),
        )
        .order_by(Habit.id)
        .all()
    )
    return records


@app.put("/notifications/settings")
def update_notification_settings(
    payload: NotificationSettingsRequest,
    database: Session = Depends(get_database_session),
    user: User = Depends(get_authenticated_user),
):
    if user.notification_time == payload.notification_time:
        return {"notification_time": user.notification_time}
    user.notification_time = payload.notification_time
    user.last_notification_at = None
    database.commit()
    return {"notification_time": user.notification_time}


def perform_daily_rollover() -> dict:
    timezone = ZoneInfo(settings.timezone)
    today = datetime.now(timezone).date()
    tomorrow = today + timedelta(days=1)
    database = next(get_database_session())
    try:
        created_count = 0
        skipped_completed_count = 0
        stopped_completed_count = 0
        habits = database.query(Habit).filter(Habit.is_active.is_(True)).all()
        for habit in habits:
            if habit.completion_count >= habit.owner.completion_goal:
                habit.is_active = False
                stopped_completed_count += 1
                continue
            today_record = (
                database.query(HabitTracking)
                .filter(
                    HabitTracking.habit_id == habit.id,
                    HabitTracking.tracking_date == today,
                )
                .first()
            )
            if (
                today_record is not None
                and today_record.status == TrackingStatus.completed
            ):
                skipped_completed_count += 1
                continue
            existing_record = (
                database.query(HabitTracking)
                .filter(
                    HabitTracking.habit_id == habit.id,
                    HabitTracking.tracking_date == tomorrow,
                )
                .first()
            )
            if existing_record is None:
                database.add(
                    HabitTracking(
                        habit_id=habit.id,
                        tracking_date=tomorrow,
                        status=TrackingStatus.pending,
                    )
                )
                created_count += 1
        database.commit()
        return {
            "created": created_count,
            "skipped_completed": skipped_completed_count,
            "stopped_completed": stopped_completed_count,
            "completion_goal_default": settings.rollout_completion_limit,
        }
    finally:
        database.close()


async def send_habit_notifications() -> dict:
    if not settings.telegram_bot_token:
        return {
            "sent": 0,
            "reason": "TELEGRAM_BOT_TOKEN is not configured",
        }
    timezone = ZoneInfo(settings.timezone)
    local_datetime = datetime.now(timezone)
    now = local_datetime.strftime("%H:%M")
    today = local_datetime.date()
    database = next(get_database_session())
    sent_count = 0
    telegram_errors = []
    try:
        users = (
            database.query(User)
            .outerjoin(Habit)
            .filter(
                or_(
                    User.notification_time.isnot(None),
                    Habit.scheduled_time.isnot(None),
                )
            )
            .distinct()
            .all()
        )
        matched_users_count = 0
        pending_habits_count = 0
        repeat_interval = max(
            1,
            settings.notification_repeat_minutes,
        )
        for user in users:
            tracking_records = (
                database.query(HabitTracking)
                .join(Habit)
                .filter(
                    Habit.user_id == user.id,
                    Habit.is_active.is_(True),
                    HabitTracking.tracking_date == today,
                    HabitTracking.status == TrackingStatus.pending,
                )
                .order_by(Habit.id)
                .all()
            )

            scheduled_records = [
                record
                for record in tracking_records
                if record.habit.scheduled_time is not None
                and is_notification_due(
                    record.habit.scheduled_time,
                    record.notification_sent_at,
                    local_datetime,
                    repeat_interval,
                )
            ]
            unscheduled_records = [
                record
                for record in tracking_records
                if record.habit.scheduled_time is None
            ]
            global_reminder_due = is_notification_due(
                user.notification_time,
                user.last_notification_at,
                local_datetime,
                repeat_interval,
            )
            records_to_notify = scheduled_records
            if global_reminder_due:
                records_to_notify += unscheduled_records
            if scheduled_records or global_reminder_due:
                matched_users_count += 1
            if not records_to_notify:
                continue
            pending_habits_count += len(records_to_notify)
            message_text = (
                "Напоминание о привычках:\n"
                + "\n".join(
                    f"- {record.habit.name}"
                    for record in records_to_notify
                )
            )
            telegram_url = (
                f"https://api.telegram.org/bot"
                f"{settings.telegram_bot_token}/sendMessage"
            )
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(
                    telegram_url,
                    json={
                        "chat_id": user.telegram_id,
                        "text": message_text,
                    },
                )
            response_data = {}
            try:
                response_data = response.json()
            except Exception:
                response_data = {}
            if response.status_code == 200 and response_data.get("ok"):
                sent_count += 1
                for record in scheduled_records:
                    record.notification_sent_at = local_datetime
                if global_reminder_due and unscheduled_records:
                    user.last_notification_at = local_datetime
            else:
                telegram_errors.append(
                    {
                        "telegram_id": user.telegram_id,
                        "status": response.status_code,
                        "error": response_data.get("description"),
                    }
                )
        database.commit()
        return {
            "sent": sent_count,
            "local_time": now,
            "timezone": settings.timezone,
            "matched_users": matched_users_count,
            "pending_habits": pending_habits_count,
            "telegram_errors": telegram_errors,
        }
    finally:
        database.close()


@app.post("/internal/notifications/run")
def run_notifications() -> dict:
    import asyncio

    return asyncio.run(send_habit_notifications())


@app.post("/internal/rollover/run")
def run_rollover() -> dict:
    return perform_daily_rollover()


@app.on_event("startup")
def start_background_scheduler() -> None:
    scheduler_timezone = ZoneInfo(settings.timezone)
    scheduler.add_job(
        perform_daily_rollover,
        "cron",
        hour=0,
        minute=5,
        timezone=scheduler_timezone,
        id="daily-habit-rollover",
        replace_existing=True,
    )
    scheduler.start()


@app.get("/internal/scheduler/status")
def get_scheduler_status() -> dict:
    return {
        "running": scheduler.running,
        "timezone": settings.timezone,
        "jobs": [
            {
                "id": job.id,
                "next_run_time": (
                    job.next_run_time.isoformat()
                    if job.next_run_time
                    else None
                ),
            }
            for job in scheduler.get_jobs()
        ],
    }


@app.on_event("shutdown")
def stop_background_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
