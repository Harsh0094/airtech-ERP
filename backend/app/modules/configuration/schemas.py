from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class ConfigurationUpdate(BaseModel):
    value: Any
    effective_at: datetime | None = None
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def timezone_if_scheduled(self):
        if self.effective_at is not None and self.effective_at.tzinfo is None:
            raise ValueError("effective_at must include a timezone")
        return self
