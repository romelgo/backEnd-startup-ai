"""
Firebase Service for Firestore and Storage
"""

import firebase_admin
from firebase_admin import credentials, firestore, storage
from datetime import datetime
from typing import Optional, Dict, Any, List
import logging
import os
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)


class FirebaseService:
    """Firebase service for managing clips and alerts"""
    
    def __init__(self):
        """Initialize Firebase Admin SDK"""
        try:
            # Check if already initialized
            if not firebase_admin._apps:
                # Load credentials
                cred_path = Path(settings.FIREBASE_CREDENTIALS_PATH)
                
                if not cred_path.exists():
                    logger.warning(f"Firebase credentials not found at {cred_path}")
                    logger.warning("Firebase features will be disabled")
                    self.enabled = False
                    return
                
                cred = credentials.Certificate(str(cred_path))
                firebase_admin.initialize_app(cred, {
                    'storageBucket': 'view-ai-45c08.firebasestorage.app'
                })
                logger.info("Firebase Admin SDK initialized successfully")
            
            self.db = firestore.client()
            self.bucket = storage.bucket()
            self.enabled = True
            
        except Exception as e:
            logger.error(f"Error initializing Firebase: {e}")
            self.enabled = False
    
    async def save_alert(
        self,
        camera_id: str,
        camera_name: str,
        zone: str,
        detection_type: str,
        track_id: int,
        confidence: float,
        severity: str = "medium",
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Save alert to Firestore
        
        Args:
            camera_id: Camera identifier
            camera_name: Camera name
            zone: Zone name
            detection_type: Type of detection (person, car, etc.)
            track_id: Track ID of detected object
            confidence: Detection confidence
            severity: Alert severity (low, medium, high)
            metadata: Additional metadata
            
        Returns:
            Alert document ID or None if failed
        """
        if not self.enabled:
            logger.warning("Firebase not enabled, skipping alert save")
            return None
        
        try:
            alert_data = {
                'camera_id': camera_id,
                'camera_name': camera_name,
                'zone': zone,
                'detection_type': detection_type,
                'track_id': track_id,
                'confidence': confidence,
                'severity': severity,
                'status': 'active',
                'timestamp': firestore.SERVER_TIMESTAMP,
                'created_at': datetime.utcnow().isoformat(),
                'metadata': metadata or {}
            }
            
            # Add to alerts collection
            doc_ref = self.db.collection('alerts').add(alert_data)
            alert_id = doc_ref[1].id
            
            logger.info(f"Alert saved: {alert_id} - {detection_type} from {camera_name}")
            return alert_id
            
        except Exception as e:
            logger.error(f"Error saving alert: {e}")
            return None
    
    async def upload_clip(
        self,
        video_path: str,
        camera_id: str,
        track_id: int,
        detection_type: str,
        confidence: float,
        duration: float,
        severity: str = "medium"
    ) -> Optional[Dict[str, Any]]:
        """
        Upload video clip to Firebase Storage and save metadata to Firestore
        
        Args:
            video_path: Local path to video file
            camera_id: Camera identifier
            track_id: Track ID of detected object
            detection_type: Type of detection
            confidence: Detection confidence
            duration: Clip duration in seconds
            severity: Clip severity
            
        Returns:
            Dict with clip_id and download_url or None if failed
        """
        if not self.enabled:
            logger.warning("Firebase not enabled, skipping clip upload")
            return None
        
        try:
            # Generate unique filename
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"clips/{camera_id}/{timestamp}_track{track_id}.mp4"
            
            # Upload to Storage with proper content type
            blob = self.bucket.blob(filename)
            blob.upload_from_filename(
                video_path,
                content_type='video/mp4'
            )
            
            # Make publicly accessible with proper ACL
            try:
                blob.make_public()
                logger.info(f"Made blob public: {filename}")
            except Exception as e:
                logger.warning(f"Could not make blob public: {e}")
            
            # Generate proper Firebase Storage URL
            # Format: https://firebasestorage.googleapis.com/v0/b/{bucket}/o/{path}?alt=media
            bucket_name = self.bucket.name
            encoded_path = filename.replace('/', '%2F')
            download_url = f"https://firebasestorage.googleapis.com/v0/b/{bucket_name}/o/{encoded_path}?alt=media"
            
            logger.info(f"Generated download URL: {download_url}")
            
            # Save metadata to Firestore
            clip_data = {
                'camera_id': camera_id,
                'track_id': track_id,
                'detection_type': detection_type,
                'confidence': confidence,
                'duration': duration,
                'severity': severity,
                'filename': filename,
                'download_url': download_url,
                'storage_path': blob.name,
                'timestamp': firestore.SERVER_TIMESTAMP,
                'created_at': datetime.utcnow().isoformat(),
                'viewed': False
            }
            
            doc_ref = self.db.collection('clips').add(clip_data)
            clip_id = doc_ref[1].id
            
            logger.info(f"Clip uploaded: {clip_id} - {filename}")
            
            return {
                'clip_id': clip_id,
                'download_url': download_url,
                'filename': filename
            }
            
        except Exception as e:
            logger.error(f"Error uploading clip: {e}")
            return None
    
    async def get_alerts(
        self,
        limit: int = 50,
        status: Optional[str] = None,
        camera_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get alerts from Firestore"""
        if not self.enabled:
            return []
        
        try:
            query = self.db.collection('alerts')
            
            if status:
                query = query.where('status', '==', status)
            
            if camera_id:
                query = query.where('camera_id', '==', camera_id)
            
            query = query.order_by('timestamp', direction=firestore.Query.DESCENDING).limit(limit)
            
            docs = query.stream()
            
            alerts = []
            for doc in docs:
                alert_data = doc.to_dict()
                alert_data['id'] = doc.id
                alerts.append(alert_data)
            
            return alerts
            
        except Exception as e:
            logger.error(f"Error getting alerts: {e}")
            return []
    
    async def get_clips(
        self,
        limit: int = 50,
        camera_id: Optional[str] = None,
        severity: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get clips from Firestore with filters"""
        if not self.enabled:
            return []
        
        try:
            query = self.db.collection('clips')
            
            if camera_id:
                query = query.where('camera_id', '==', camera_id)
            
            if severity:
                query = query.where('severity', '==', severity)
            
            if start_date:
                query = query.where('created_at', '>=', start_date)
            
            if end_date:
                query = query.where('created_at', '<=', end_date)
            
            query = query.order_by('timestamp', direction=firestore.Query.DESCENDING).limit(limit)
            
            docs = query.stream()
            
            clips = []
            for doc in docs:
                clip_data = doc.to_dict()
                clip_data['id'] = doc.id
                clips.append(clip_data)
            
            return clips
            
        except Exception as e:
            logger.error(f"Error getting clips: {e}")
            return []
    
    async def get_unread_alerts_count(self) -> int:
        """Get count of unread/active alerts"""
        if not self.enabled:
            return 0
        
        try:
            query = self.db.collection('alerts').where('status', '==', 'active')
            docs = query.stream()
            return len(list(docs))
            
        except Exception as e:
            logger.error(f"Error getting unread alerts count: {e}")
            return 0
    
    async def mark_alert_as_read(self, alert_id: str) -> bool:
        """Mark alert as read"""
        if not self.enabled:
            return False
        
        try:
            self.db.collection('alerts').document(alert_id).update({
                'status': 'read',
                'read_at': firestore.SERVER_TIMESTAMP
            })
            return True
            
        except Exception as e:
            logger.error(f"Error marking alert as read: {e}")
            return False


# Global instance
firebase_service = FirebaseService()
