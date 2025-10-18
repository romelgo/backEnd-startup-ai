"""
Camera Manager - Handles multiple camera streams
"""

import cv2
import asyncio
import logging
from typing import Dict, List, Optional, Callable
from datetime import datetime
import time
import yt_dlp
import numpy as np

from app.config import settings
from app.models.schemas import CameraInfo, Detection, DetectionResult
from app.services.detection_service import DetectionService

logger = logging.getLogger(__name__)


class Camera:
    """Individual camera handler"""
    
    def __init__(self, camera_id: str, name: str, zone: str, url: str, detection_service: DetectionService):
        self.id = camera_id
        self.name = name
        self.zone = zone
        self.url = url
        self.detection_service = detection_service
        
        self.is_running = False
        self.cap: Optional[cv2.VideoCapture] = None
        self.current_detections: List[Detection] = []
        self.current_frame: Optional[np.ndarray] = None
        self.annotated_frame: Optional[bytes] = None
        self.fps = 0.0
        self.frame_count = 0
        self.start_time = time.time()
        
        self.subscribers: List[Callable] = []
        self.task: Optional[asyncio.Task] = None
    
    def get_youtube_stream_url(self) -> Optional[str]:
        """Extract direct stream URL from YouTube"""
        try:
            ydl_opts = {
                'format': 'best[ext=mp4]/best',
                'quiet': True,
                'no_warnings': True,
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
                return info['url']
        except Exception as e:
            logger.error(f"Error extracting YouTube URL for {self.id}: {e}")
            return None
    
    async def start(self):
        """Start camera processing"""
        if self.is_running:
            return
        
        logger.info(f"Starting camera {self.id}...")
        
        # Get stream URL
        stream_url = self.get_youtube_stream_url()
        if not stream_url:
            logger.error(f"Failed to get stream URL for {self.id}")
            return
        
        # Open video capture
        self.cap = cv2.VideoCapture(stream_url)
        
        if not self.cap.isOpened():
            logger.error(f"Failed to open camera {self.id}")
            return
        
        self.is_running = True
        self.start_time = time.time()
        
        # Start processing task
        self.task = asyncio.create_task(self._process_loop())
        
        logger.info(f"Camera {self.id} started successfully")
    
    async def stop(self):
        """Stop camera processing"""
        if not self.is_running:
            return
        
        logger.info(f"Stopping camera {self.id}...")
        
        self.is_running = False
        
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        
        if self.cap:
            self.cap.release()
            self.cap = None
        
        logger.info(f"Camera {self.id} stopped")
    
    async def _process_loop(self):
        """Main processing loop"""
        frame_time = time.time()
        frame_count = 0
        
        try:
            while self.is_running:
                # Read frame
                ret, frame = self.cap.read()
                
                if not ret:
                    logger.warning(f"Failed to read frame from {self.id}, reconnecting...")
                    await asyncio.sleep(1)
                    
                    # Try to reconnect
                    stream_url = self.get_youtube_stream_url()
                    if stream_url:
                        self.cap = cv2.VideoCapture(stream_url)
                    continue
                
                # Resize frame for faster processing
                frame = cv2.resize(frame, (1280, 720))
                
                self.current_frame = frame
                
                # Run detection and tracking
                detections, annotated_frame = self.detection_service.detect_and_track(frame)
                
                self.current_detections = detections
                
                # Encode frame for streaming
                _, buffer = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                self.annotated_frame = buffer.tobytes()
                
                # Calculate FPS
                frame_count += 1
                if time.time() - frame_time >= 1.0:
                    self.fps = frame_count / (time.time() - frame_time)
                    frame_count = 0
                    frame_time = time.time()
                
                # Notify subscribers
                await self._notify_subscribers()
                
                # Control frame rate (~30 FPS)
                await asyncio.sleep(0.033)
        
        except asyncio.CancelledError:
            logger.info(f"Camera {self.id} processing cancelled")
        except Exception as e:
            logger.error(f"Error in camera {self.id} processing: {e}")
    
    async def _notify_subscribers(self):
        """Notify all subscribers of new detections"""
        if not self.subscribers:
            return
        
        data = {
            "camera_id": self.id,
            "timestamp": datetime.now().isoformat(),
            "detections": [det.model_dump() for det in self.current_detections],
            "fps": self.fps
        }
        
        for callback in self.subscribers:
            try:
                callback(data)
            except Exception as e:
                logger.error(f"Error notifying subscriber: {e}")
    
    def subscribe(self, callback: Callable):
        """Subscribe to detection updates"""
        self.subscribers.append(callback)
    
    def unsubscribe(self, callback: Callable):
        """Unsubscribe from detection updates"""
        if callback in self.subscribers:
            self.subscribers.remove(callback)
    
    def get_info(self) -> CameraInfo:
        """Get camera information"""
        return CameraInfo(
            id=self.id,
            name=self.name,
            zone=self.zone,
            url=self.url,
            status="active" if self.is_running else "inactive",
            is_live=self.is_running,
            current_detections=len(self.current_detections)
        )


class CameraManager:
    """Manages multiple cameras"""
    
    def __init__(self, detection_service: DetectionService):
        self.detection_service = detection_service
        self.cameras: Dict[str, Camera] = {}
        self.start_time = time.time()
        
        # Initialize cameras from config
        self._init_cameras()
    
    def _init_cameras(self):
        """Initialize cameras from configuration"""
        camera_configs = [
            #("camera-1", "Camera 1", "Zone 1", settings.CAMERA_1_URL),
            ("camera-2", "Camera 2", "Zone 2", settings.CAMERA_2_URL),
            #("camera-3", "Camera 3", "Zone 3", settings.CAMERA_3_URL),
            #("camera-4", "Camera 4", "Zone 4", settings.CAMERA_4_URL),
        ]
        
        for camera_id, name, zone, url in camera_configs:
            camera = Camera(camera_id, name, zone, url, self.detection_service)
            self.cameras[camera_id] = camera
        
        logger.info(f"Initialized {len(self.cameras)} cameras")
    
    async def start_all_cameras(self):
        """Start all cameras"""
        logger.info("Starting all cameras...")
        tasks = [camera.start() for camera in self.cameras.values()]
        await asyncio.gather(*tasks)
        logger.info("All cameras started")
    
    async def stop_all_cameras(self):
        """Stop all cameras"""
        logger.info("Stopping all cameras...")
        tasks = [camera.stop() for camera in self.cameras.values()]
        await asyncio.gather(*tasks)
        logger.info("All cameras stopped")
    
    async def start_camera(self, camera_id: str) -> bool:
        """Start a specific camera"""
        camera = self.cameras.get(camera_id)
        if camera:
            await camera.start()
            return True
        return False
    
    async def stop_camera(self, camera_id: str) -> bool:
        """Stop a specific camera"""
        camera = self.cameras.get(camera_id)
        if camera:
            await camera.stop()
            return True
        return False
    
    def get_camera(self, camera_id: str) -> Optional[CameraInfo]:
        """Get camera info"""
        camera = self.cameras.get(camera_id)
        return camera.get_info() if camera else None
    
    def get_cameras_info(self) -> List[CameraInfo]:
        """Get all cameras info"""
        return [camera.get_info() for camera in self.cameras.values()]
    
    def get_detections(self, camera_id: str) -> Optional[List[Detection]]:
        """Get current detections for a camera"""
        camera = self.cameras.get(camera_id)
        return camera.current_detections if camera else None
    
    def get_frame(self, camera_id: str) -> Optional[bytes]:
        """Get current annotated frame for a camera"""
        camera = self.cameras.get(camera_id)
        return camera.annotated_frame if camera else None
    
    def subscribe_camera(self, camera_id: str, callback: Callable):
        """Subscribe to camera updates"""
        camera = self.cameras.get(camera_id)
        if camera:
            camera.subscribe(callback)
    
    def unsubscribe_camera(self, camera_id: str):
        """Unsubscribe from camera updates"""
        camera = self.cameras.get(camera_id)
        if camera:
            camera.subscribers.clear()
    
    def get_stats(self) -> dict:
        """Get system statistics"""
        total_detections = sum(
            len(camera.current_detections) 
            for camera in self.cameras.values()
        )
        
        active_cameras = sum(
            1 for camera in self.cameras.values() 
            if camera.is_running
        )
        
        avg_fps = sum(
            camera.fps for camera in self.cameras.values()
        ) / len(self.cameras) if self.cameras else 0
        
        return {
            "total_cameras": len(self.cameras),
            "active_cameras": active_cameras,
            "total_detections": total_detections,
            "fps_average": round(avg_fps, 2),
            "uptime_seconds": round(time.time() - self.start_time, 2)
        }
