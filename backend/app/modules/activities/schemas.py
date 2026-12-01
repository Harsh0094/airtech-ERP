from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ActivityCreate(BaseModel):
    enquiry_id: UUID
    activity_type: Literal["Follow-up", "Meeting", "Site Visit"]
    title: str = Field(min_length=1, max_length=240)
    starts_at: datetime
    ends_at: datetime | None = None
    participants: list[str] = Field(default_factory=list)
    notes: str | None = None
    location: str | None = None
    site_checklist: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_times(self):
        if self.starts_at.tzinfo is None:
            raise ValueError("Start time must include a timezone")
        if self.ends_at is not None:
            if self.ends_at.tzinfo is None:
                raise ValueError("End time must include a timezone")
            if self.ends_at <= self.starts_at:
                raise ValueError("End time must be after the start time")
        return self


class ActivityComplete(BaseModel):
    outcome: str = Field(min_length=1, max_length=160)
    remarks: str | None = None
    next_follow_up_at: datetime | None = None

    @model_validator(mode="after")
    def next_time_has_zone(self):
        if self.next_follow_up_at is not None and self.next_follow_up_at.tzinfo is None:
            raise ValueError("Next follow-up time must include a timezone")
        return self


class ActivityReschedule(BaseModel):
    starts_at: datetime
    ends_at: datetime | None = None
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def valid_times(self):
        if self.starts_at.tzinfo is None:
            raise ValueError("Start time must include a timezone")
        if self.ends_at is not None:
            if self.ends_at.tzinfo is None or self.ends_at <= self.starts_at:
                raise ValueError("End time must be after the start time and include a timezone")
        return self


class ActivityCancellation(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
