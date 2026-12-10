"""Pydantic v2 request and response schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth ----------
class UserRegister(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    phone: Optional[str] = None
    contact_preference: str = "in_app"
    consent_accepted: bool = True


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str
    role: str
    contact_preference: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


# ---------- Images ----------
class ImagePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    public_url: str
    mime_type: str
    privacy_redacted: bool
    created_at: datetime


# ---------- Items ----------
class ItemPublic(BaseModel):
    """Public item view: NEVER exposes hidden_details."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    type: str
    status: str
    title: str
    description: str
    category: str
    distinguishing_marks: Optional[str] = None
    custody_location: Optional[str] = None
    attributes_json: Dict[str, Any] = Field(default_factory=dict)
    lat: float
    lng: float
    radius_meters: int
    location_text: str
    timestamp: datetime
    contact_preference: str
    is_flagged: bool
    images: List[ImagePublic] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ItemOwnerView(ItemPublic):
    """Owner/admin view that includes hidden_details."""

    hidden_details: Dict[str, Any] = Field(default_factory=dict)


# ---------- Matches ----------
class MatchPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    lost_id: str
    found_id: str
    score: float
    score_breakdown: Dict[str, Any]
    explanation: str
    status: str
    admin_override_note: Optional[str] = None
    lost_item: Optional[ItemPublic] = None
    found_item: Optional[ItemPublic] = None
    created_at: datetime


class MatchOverrideRequest(BaseModel):
    status: str = Field(pattern="^(Verified|Rejected|Escalated|Returned/Closed)$")
    note: str = Field(min_length=3, max_length=500)


# ---------- Verification ----------
class VerificationQuestionPublic(BaseModel):
    """Question presented to claimant (no expected answer leaked)."""

    id: str
    question: str
    hint: Optional[str] = None


class VerificationStartResponse(BaseModel):
    verification_id: str
    match_id: str
    status: str
    attempts: int
    max_attempts: int
    questions: List[VerificationQuestionPublic]


class VerificationAnswerItem(BaseModel):
    question_id: str
    answer: str = Field(min_length=1, max_length=500)


class VerificationAnswerRequest(BaseModel):
    answers: List[VerificationAnswerItem]


class VerificationResultResponse(BaseModel):
    verification_id: str
    match_id: str
    status: str
    confidence: float
    attempts: int
    max_attempts: int
    fraud_flags: List[str] = Field(default_factory=list)
    feedback: str


# ---------- Handover ----------
class HandoverCreate(BaseModel):
    location_name: str = Field(min_length=2, max_length=200)
    location_address: str = Field(min_length=2, max_length=300)
    scheduled_time: datetime
    custody_type: str = "security_desk"
    consent_share_contact: bool = False
    notes: Optional[str] = None


class HandoverPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    match_id: str
    location_name: str
    location_address: str
    scheduled_time: datetime
    custody_type: str
    status: str
    owner_consent_contact: bool
    finder_consent_contact: bool
    notes: Optional[str] = None
    created_at: datetime


# ---------- Messages & Notifications ----------
class MessageCreate(BaseModel):
    match_id: str
    content: str = Field(min_length=1, max_length=2000)


class MessagePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    match_id: str
    sender_id: str
    sender_label: str = "Participant"
    content: str
    was_redacted: bool
    created_at: datetime


class NotificationPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    message: str
    template: str
    payload_json: Dict[str, Any]
    is_read: bool
    channel: str
    created_at: datetime


# ---------- Audit & Admin ----------
class AuditLogPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    item_id: Optional[str] = None
    match_id: Optional[str] = None
    agent_action: str
    tool_used: str
    reasoning: str
    confidence: Optional[float] = None
    payload_json: Dict[str, Any]
    created_at: datetime


class AbuseReportCreate(BaseModel):
    target_item_id: Optional[str] = None
    target_match_id: Optional[str] = None
    reason: str = Field(min_length=5, max_length=1000)


class AdminAnalytics(BaseModel):
    total_items: int
    total_lost: int
    total_found: int
    total_matches: int
    verified_matches: int
    recovered_items: int
    recovery_rate_pct: float
    avg_hours_to_recover: Optional[float] = None
    flagged_verifications: int
    top_categories: List[Dict[str, Any]]
    hotspots: List[Dict[str, Any]]
