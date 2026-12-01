from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field


def utc_now():
    return datetime.now(timezone.utc)


class Camera(BaseModel):
    camera_id: str
    name: str
    location: str
    source: Optional[str] = None
    status: str = "offline"


class ObservationEvent(BaseModel):
    event_type: Literal["observation"] = "observation"
    camera_id: str
    timestamp_utc: datetime = Field(default_factory=utc_now)
    local_track_id: int
    bbox_xyxy: list[float] = Field(min_length=4, max_length=4)
    detector_confidence: float = Field(ge=0, le=1)
    frame_id: int
    appearance_embedding: Optional[list[float]] = None


class CameraSwitchEvent(BaseModel):
    event_type: Literal["camera_switch"] = "camera_switch"
    global_track_id: str
    camera_id: str
    timestamp_utc: datetime = Field(default_factory=utc_now)
    status: Literal["confirmed", "candidate", "unresolved"]
    reason: str


class TrackSelection(BaseModel):
    global_track_id: str
