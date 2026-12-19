from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CaptureMethod = Literal["notification", "share", "document", "manual"]
RecordType = Literal["assignment", "notice", "circular", "homework", "other"]


class CaptureIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    id: UUID
    source_package: str | None = Field(default=None, max_length=255)
    capture_method: CaptureMethod
    notification_key: str | None = Field(default=None, max_length=2048)
    notification_id: int | None = None
    notification_tag: str | None = Field(default=None, max_length=1024)
    posted_at: datetime | None = None
    title: str | None = Field(default=None, max_length=1000)
    text: str | None = Field(default=None, max_length=32768)
    big_text: str | None = Field(default=None, max_length=32768)
    raw_text: str = Field(max_length=65536)
    raw_metadata_json: str = Field(max_length=65536)
    record_type: RecordType = "other"
    confidence: float = Field(default=0, ge=0, le=1)
    processing_status: Literal["classified", "unclassified"] = "unclassified"
    captured_at: datetime

    @field_validator("raw_metadata_json")
    @classmethod
    def metadata_must_be_json(cls, value: str) -> str:
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError("raw_metadata_json must contain valid JSON") from exc
        if not isinstance(parsed, dict):
            raise ValueError("raw_metadata_json must be a JSON object")
        return value

    @field_validator("captured_at", "posted_at")
    @classmethod
    def timestamps_are_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamps must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def notification_source_is_original_app(self):
        if self.capture_method == "notification" and self.source_package != "com.mpbirlafoundation":
            raise ValueError("notification captures must come from com.mpbirlafoundation")
        return self


class PairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairing_code: str = Field(min_length=16, max_length=128)
    device_name: str = Field(min_length=1, max_length=120)
    device_role: Literal["dashboard", "companion"]


class PairResponse(BaseModel):
    device_id: UUID
    access_token: str
    device_role: Literal["dashboard", "companion"]


class AttachmentResponse(BaseModel):
    id: UUID
    display_name: str
    mime_type: str
    size_bytes: int
    sha256: str


class CaptureResponse(BaseModel):
    id: UUID
    source_package: str | None
    capture_method: CaptureMethod
    notification_key: str | None
    notification_id: int | None
    notification_tag: str | None
    posted_at: datetime | None
    title: str | None
    text: str | None
    big_text: str | None
    raw_text: str
    raw_metadata_json: str
    record_type: RecordType
    confidence: float
    processing_status: str
    captured_at: datetime
    received_at: datetime
    sync_status: Literal["received"] = "received"
    attachments: list[AttachmentResponse]


class CaptureReceipt(BaseModel):
    capture_id: UUID
    duplicate: bool
    sync_status: Literal["received"] = "received"
