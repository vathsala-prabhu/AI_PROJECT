"""Database tables: users, analyses (reports), journal entries, recommendations, audit trails, and feedback."""
from datetime import datetime, timezone
import json

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user", index=True)
    account_status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Profile / journal settings (all optional)
    full_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bio: Mapped[str | None] = mapped_column(String(500), nullable=True)
    journaling_goal: Mapped[str | None] = mapped_column(String(300), nullable=True)
    journaling_frequency: Mapped[str | None] = mapped_column(String(30), nullable=True)
    preferred_time: Mapped[str | None] = mapped_column(String(30), nullable=True)

    # Relationships
    analyses: Mapped[list["Analysis"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    journal_entries: Mapped[list["JournalEntry"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    recommendations: Mapped[list["Recommendation"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    feedbacks: Mapped[list["UserFeedback"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    audit_trails: Mapped[list["AuditTrail"]] = relationship(back_populates="user")

    @property
    def user_id(self) -> int:
        return self.id


class Analysis(Base):
    """Table 6: Reports / Analyses. Preserves existing analyses table."""
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[str] = mapped_column(String(20), default="text")
    input_text: Mapped[str] = mapped_column(Text)
    compound: Mapped[float] = mapped_column(Float)
    positive: Mapped[float] = mapped_column(Float)
    negative: Mapped[float] = mapped_column(Float)
    neutral: Mapped[float] = mapped_column(Float)
    label: Mapped[str] = mapped_column(String(10))
    emotion: Mapped[str | None] = mapped_column(String(20), nullable=True)
    predicted_emotions: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="analyses")
    journal_entries: Mapped[list["JournalEntry"]] = relationship(back_populates="report")
    recommendations: Mapped[list["Recommendation"]] = relationship(back_populates="report")
    feedbacks: Mapped[list["UserFeedback"]] = relationship(back_populates="report")

    @property
    def report_id(self) -> int:
        return self.id


# Alias for Table 6: Reports
Report = Analysis


class JournalEntry(Base):
    """Table 2: Journal Entries."""
    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    journal_text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(50), default="text")
    report_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="journal_entries")
    report: Mapped["Analysis | None"] = relationship(back_populates="journal_entries")

    @property
    def journal_id(self) -> int:
        return self.id


class Recommendation(Base):
    """Table 3: Recommendations."""
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True)
    recommendation_text: Mapped[str] = mapped_column(Text)
    associated_emotion: Mapped[str] = mapped_column(String(50), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="recommendations")
    report: Mapped["Analysis | None"] = relationship(back_populates="recommendations")
    feedbacks: Mapped[list["UserFeedback"]] = relationship(back_populates="recommendation")

    @property
    def recommendation_id(self) -> int:
        return self.id


class UserFeedback(Base):
    """Table 5: User Feedback."""
    __tablename__ = "user_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    recommendation_id: Mapped[int | None] = mapped_column(ForeignKey("recommendations.id", ondelete="SET NULL"), nullable=True, index=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True)
    feedback_status: Mapped[str] = mapped_column(String(20), index=True)  # 'accepted' or 'rejected'
    rejection_reason: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    rejection_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # Relationships
    user: Mapped["User"] = relationship(back_populates="feedbacks")
    recommendation: Mapped["Recommendation | None"] = relationship(back_populates="feedbacks")
    report: Mapped["Analysis | None"] = relationship(back_populates="feedbacks")

    @property
    def feedback_id(self) -> int:
        return self.id


class AuditTrail(Base):
    """Table 4: Audit Trails."""
    __tablename__ = "audit_trails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    journal_id: Mapped[int | None] = mapped_column(ForeignKey("journal_entries.id", ondelete="SET NULL"), nullable=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    # Relationships
    user: Mapped["User | None"] = relationship(back_populates="audit_trails")

    @property
    def audit_id(self) -> int:
        return self.id
