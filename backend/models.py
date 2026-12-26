import enum

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from backend.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, index=True, nullable=False)
    telegram_username = Column(String(255), nullable=True)
    password_hash = Column(String(255), nullable=True)
    notification_time = Column(String(5), nullable=True)
    last_notification_at = Column(DateTime(timezone=True), nullable=True)
    completion_goal = Column(Integer, nullable=False, default=21)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    habits = relationship(
        "Habit",
        back_populates="owner",
        cascade="all, delete-orphan",
    )


class Habit(Base):
    __tablename__ = "habits"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    scheduled_time = Column(String(5), nullable=True)
    start_time = Column(String(5), nullable=True)
    end_time = Column(String(5), nullable=True)
    completion_count = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    owner = relationship("User", back_populates="habits")
    tracking_records = relationship(
        "HabitTracking",
        back_populates="habit",
        cascade="all, delete-orphan",
    )


class TrackingStatus(str, enum.Enum):
    completed = "completed"
    missed = "missed"
    pending = "pending"


class HabitTracking(Base):
    __tablename__ = "habit_tracking"
    __table_args__ = (
        UniqueConstraint("habit_id", "tracking_date", name="habit_day_unique"),
    )

    id = Column(Integer, primary_key=True)
    habit_id = Column(
        Integer,
        ForeignKey("habits.id"),
        nullable=False,
        index=True,
    )
    tracking_date = Column(Date, nullable=False, index=True)
    status = Column(
        Enum(TrackingStatus),
        nullable=False,
        default=TrackingStatus.pending,
    )
    notification_sent_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    habit = relationship("Habit", back_populates="tracking_records")
