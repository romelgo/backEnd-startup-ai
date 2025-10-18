"""
Pydantic models for API requests and responses
"""

from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime


class BoundingBox(BaseModel):
    """Bounding box coordinates"""
    x: float
    y: float
    width: float
    height: float


class Detection(BaseModel):
    """Single object detection"""
    track_id: int
    class_name: str
    confidence: float
    bbox: BoundingBox


class DetectionResult(BaseModel):
    """Detection result for a frame"""
    camera_id: str
    timestamp: datetime
    detections: List[Detection]
    fps: float


class CameraInfo(BaseModel):
    """Camera information"""
    id: str
    name: str
    zone: str
    url: str
    status: str  # "active", "inactive", "error"
    is_live: bool
    current_detections: int = 0


class AlertCreate(BaseModel):
    """Alert creation request"""
    camera_id: str
    camera_name: str
    zone: str
    alert_type: str
    severity: str
    description: str
    detections: List[Detection]


class SystemStats(BaseModel):
    """System statistics"""
    total_cameras: int
    active_cameras: int
    total_detections: int
    fps_average: float
    uptime_seconds: float
