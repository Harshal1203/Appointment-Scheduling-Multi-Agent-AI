import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Text, DateTime, Integer, Boolean,
    ForeignKey, Enum as SAEnum
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.sql import func
import enum


class Base(DeclarativeBase):
    pass


class UserRole(str, enum.Enum):
    orchestrator = "orchestrator"
    provider = "provider"
    seeker = "seeker"


class AppointmentStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    cancelled = "cancelled"
    completed = "completed"


class MatchingStrategy(str, enum.Enum):
    prefer_entity = "prefer_entity"       # Seeker picks named provider
    prefer_timeslot = "prefer_timeslot"   # Seeker picks slot, provider hidden
    random = "random"                      # System auto-assigns


class SlotStatus(str, enum.Enum):
    free = "free"
    booked = "booked"


class QueueStatus(str, enum.Enum):
    waiting = "waiting"
    matched = "matched"
    expired = "expired"


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255))
    role = Column(SAEnum(UserRole), nullable=False)

    # Provider attributes: {"specialization": "orthopedics", "skills": ["python", "sql"]}
    # Seeker preferences: {"auto_approve": true, "available_window": {"start": "10:00", "end": "17:00"}}
    attributes = Column(JSONB, default=dict)
    preferences = Column(JSONB, default=dict)

    # Google Calendar OAuth tokens (stored encrypted in real prod — fine for demo)
    google_tokens = Column(JSONB, nullable=True)

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    provided_appointments = relationship(
        "Appointment", foreign_keys="Appointment.provider_id", back_populates="provider"
    )
    sought_appointments = relationship(
        "Appointment", foreign_keys="Appointment.seeker_id", back_populates="seeker"
    )
    availability_slots = relationship("AvailabilitySlot", back_populates="user")
    queue_entries = relationship("Queue", back_populates="seeker")

    def __repr__(self):
        return f"<User {self.email} [{self.role}]>"


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    appointment_type = Column(String(100), nullable=False)  # 'interview' | 'medical' | 'sales'
    provider_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    seeker_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    status = Column(SAEnum(AppointmentStatus), default=AppointmentStatus.pending)
    scheduled_at = Column(DateTime(timezone=True))
    duration_minutes = Column(Integer, default=30)

    # Google Calendar event IDs
    provider_google_event_id = Column(String(255))
    seeker_google_event_id = Column(String(255))

    matching_strategy = Column(SAEnum(MatchingStrategy))
    notes = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    provider = relationship("User", foreign_keys=[provider_id], back_populates="provided_appointments")
    seeker = relationship("User", foreign_keys=[seeker_id], back_populates="sought_appointments")

    def __repr__(self):
        return f"<Appointment {self.appointment_type} [{self.status}] @ {self.scheduled_at}>"


class AvailabilitySlot(Base):
    __tablename__ = "availability_slots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True), nullable=False)
    status = Column(SAEnum(SlotStatus), default=SlotStatus.free)
    google_event_id = Column(String(255))

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="availability_slots")

    def __repr__(self):
        return f"<Slot {self.start_time} - {self.end_time} [{self.status}]>"


class Configuration(Base):
    __tablename__ = "configurations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    appointment_type = Column(String(100), unique=True, nullable=False)
    duration_minutes = Column(Integer, default=30)
    matching_strategy = Column(SAEnum(MatchingStrategy), default=MatchingStrategy.prefer_entity)
    max_days_ahead = Column(Integer, default=30)
    min_retry_hours = Column(Integer, default=24)

    # What provider attributes are required for this appointment type
    # e.g. {"specialization": "required", "skills": "required"}
    required_provider_attributes = Column(JSONB, default=dict)

    # Who initiates the appointment conversation
    # 'seeker' | 'orchestrator' | 'provider'
    initiator = Column(String(50), default="seeker")

    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Config {self.appointment_type}>"


class Queue(Base):
    """Unmatched seeker requests waiting for a slot to open up."""
    __tablename__ = "queue"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    seeker_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    appointment_type = Column(String(100), nullable=False)

    # Seeker's preferred time windows: [{"start": "2025-09-01T10:00:00Z", "end": "2025-09-01T12:00:00Z"}]
    preferred_windows = Column(JSONB, default=list)

    # Provider attributes seeker requires: {"specialization": "orthopedics"}
    required_attributes = Column(JSONB, default=dict)

    status = Column(SAEnum(QueueStatus), default=QueueStatus.waiting)
    matched_appointment_id = Column(UUID(as_uuid=True), ForeignKey("appointments.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    seeker = relationship("User", back_populates="queue_entries")

    def __repr__(self):
        return f"<Queue {self.appointment_type} [{self.status}]>"


class AuditLog(Base):
    """Every inter-agent message and system decision. Streamed live to UI."""
    __tablename__ = "audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    from_agent = Column(String(100))   # 'orchestrator' | 'matching' | 'system' | 'user'
    to_agent = Column(String(100))     # 'orchestrator' | 'matching' | 'seeker' | 'gmail' | 'calendar'
    message = Column(Text, nullable=False)
    payload = Column(JSONB, default=dict)
    conversation_id = Column(String(255), index=True)
    level = Column(String(20), default="info")  # 'info' | 'warning' | 'error'

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<AuditLog [{self.from_agent}→{self.to_agent}]: {self.message[:50]}>"


class OTPCode(Base):
    """Short-lived OTP codes for email authentication."""
    __tablename__ = "otp_codes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), nullable=False, index=True)
    code = Column(String(6), nullable=False)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<OTP {self.email} expires={self.expires_at}>"