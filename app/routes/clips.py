"""
Clips API Routes
"""

from fastapi import APIRouter, Query
from typing import Optional, List
from datetime import datetime

from app.services.firebase_service import firebase_service
from app.models.schemas import ClipResponse, AlertResponse

router = APIRouter(prefix="/api/clips", tags=["clips"])


@router.get("/", response_model=List[ClipResponse])
async def get_clips(
    camera_id: Optional[str] = Query(None, description="Filter by camera ID"),
    severity: Optional[str] = Query(None, description="Filter by severity (low, medium, high)"),
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    limit: int = Query(50, ge=1, le=100, description="Maximum number of clips to return")
):
    """Get recorded clips with optional filters"""
    clips = await firebase_service.get_clips(
        limit=limit,
        camera_id=camera_id,
        severity=severity,
        start_date=start_date,
        end_date=end_date
    )
    
    return [
        ClipResponse(
            id=clip['id'],
            camera_id=clip['camera_id'],
            track_id=clip['track_id'],
            detection_type=clip['detection_type'],
            confidence=clip['confidence'],
            duration=clip['duration'],
            severity=clip['severity'],
            download_url=clip['download_url'],
            filename=clip['filename'],
            timestamp=clip.get('created_at', ''),
            viewed=clip.get('viewed', False)
        )
        for clip in clips
    ]


@router.get("/alerts", response_model=List[AlertResponse])
async def get_alerts(
    status: Optional[str] = Query(None, description="Filter by status (active, read)"),
    camera_id: Optional[str] = Query(None, description="Filter by camera ID"),
    limit: int = Query(50, ge=1, le=100, description="Maximum number of alerts to return")
):
    """Get alerts with optional filters"""
    alerts = await firebase_service.get_alerts(
        limit=limit,
        status=status,
        camera_id=camera_id
    )
    
    return [
        AlertResponse(
            id=alert['id'],
            camera_id=alert['camera_id'],
            camera_name=alert['camera_name'],
            zone=alert['zone'],
            detection_type=alert['detection_type'],
            track_id=alert['track_id'],
            confidence=alert['confidence'],
            severity=alert['severity'],
            status=alert['status'],
            timestamp=alert.get('created_at', ''),
            metadata=alert.get('metadata', {})
        )
        for alert in alerts
    ]


@router.get("/alerts/count")
async def get_unread_alerts_count():
    """Get count of unread alerts"""
    count = await firebase_service.get_unread_alerts_count()
    return {"count": count}


@router.post("/alerts/{alert_id}/read")
async def mark_alert_as_read(alert_id: str):
    """Mark an alert as read"""
    success = await firebase_service.mark_alert_as_read(alert_id)
    
    if success:
        return {"message": "Alert marked as read", "alert_id": alert_id}
    else:
        return {"message": "Failed to mark alert as read", "alert_id": alert_id}
