from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator


def valid_clock(value: str) -> str:
    try:
        hour, minute = (int(part) for part in value.split(":"))
    except (ValueError, TypeError):
        raise ValueError("Time must use HH:MM") from None
    if len(value) != 5 or not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError("Time must use HH:MM")
    return value


class RecordingPolicyInput(BaseModel):
    mode: Literal["off", "continuous", "scheduled", "motion"]
    schedule_start: str = "00:00"
    schedule_end: str = "23:59"
    schedule_days: list[int] = Field(default_factory=lambda: list(range(7)))
    schedule_timezone: str = "UTC"
    motion_threshold: float = Field(default=12.0, ge=1, le=100)
    motion_clip_seconds: int = Field(default=30, ge=2, le=3600)
    retention_days: int = Field(default=14, ge=1, le=365)

    _validate_start = field_validator("schedule_start")(valid_clock)
    _validate_end = field_validator("schedule_end")(valid_clock)

    @field_validator("schedule_days")
    @classmethod
    def validate_days(cls, value: list[int]) -> list[int]:
        if not value or len(set(value)) != len(value) or any(day < 0 or day > 6 for day in value):
            raise ValueError("Schedule days must be unique weekdays from 0 through 6")
        return sorted(value)

    @field_validator("schedule_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown schedule timezone") from exc
        return value
