"""Pydantic models describing the data the API accepts and returns."""
from typing import Any
from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    # Optional so missing field gets friendly validation message
    text: str | None = None


class RegisterRequest(BaseModel):
    username: str | None = None
    email: str | None = None
    password: str | None = None


class LoginRequest(BaseModel):
    username: str | None = None  # username OR email
    password: str | None = None


class ProfileUpdate(BaseModel):
    full_name: str | None = None
    bio: str | None = None
    journaling_goal: str | None = None
    journaling_frequency: str | None = None
    preferred_time: str | None = None


class RecommendRequest(BaseModel):
    dominant_emotion: str
    detected_emotions: list[str] | None = None
    count: int = 3


class FeedbackRequest(BaseModel):
    feedback: str = Field(..., description="'accept', 'reject', 'accepted', or 'rejected'")
    recommendation_id: int | None = None
    report_id: int | None = None
    emotion: str | None = None
    recommendation: str | None = None
    rejection_reason: str | None = None
    rejection_comment: str | None = None


class UserStatusUpdate(BaseModel):
    account_status: str = Field(..., description="'active' or 'inactive'")
