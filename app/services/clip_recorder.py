"""
Clip Recorder Service
Records video clips when objects are detected
"""

import cv2
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
import logging
import asyncio
from pathlib import Path
import tempfile
from collections import deque

from app.services.firebase_service import firebase_service

logger = logging.getLogger(__name__)


class ClipRecorder:
    """Records video clips for detected objects"""
    
    def __init__(
        self,
        camera_id: str,
        camera_name: str,
        zone: str,
        buffer_seconds: int = 5,
        clip_duration: int = 10,
        fps: int = 15
    ):
        """
        Initialize clip recorder
        
        Args:
            camera_id: Camera identifier
            camera_name: Camera name
            zone: Zone name
            buffer_seconds: Seconds to keep in buffer before detection
            clip_duration: Total clip duration in seconds
            fps: Frames per second for recording
        """
        self.camera_id = camera_id
        self.camera_name = camera_name
        self.zone = zone
        self.buffer_seconds = buffer_seconds
        self.clip_duration = clip_duration
        self.fps = fps
        
        # Frame buffer (circular buffer)
        max_buffer_frames = buffer_seconds * fps
        self.frame_buffer = deque(maxlen=max_buffer_frames)
        
        # Active recordings (track_id -> recording_data)
        self.active_recordings: Dict[int, Dict[str, Any]] = {}
        
        # Temp directory for clips
        self.temp_dir = Path(tempfile.gettempdir()) / "secureview_clips"
        self.temp_dir.mkdir(exist_ok=True)
        
        logger.info(f"ClipRecorder initialized for {camera_name}")
    
    def add_frame(self, frame: np.ndarray, timestamp: datetime):
        """Add frame to buffer with validation"""
        # Validate frame before adding
        if frame is None:
            logger.warning("Attempted to add None frame to buffer")
            return
        
        if not isinstance(frame, np.ndarray):
            logger.warning(f"Invalid frame type: {type(frame)}")
            return
        
        if frame.size == 0:
            logger.warning("Attempted to add empty frame to buffer")
            return
        
        # Check frame dimensions
        if len(frame.shape) < 2:
            logger.warning(f"Invalid frame shape: {frame.shape}")
            return
        
        try:
            self.frame_buffer.append({
                'frame': frame.copy(),
                'timestamp': timestamp
            })
        except Exception as e:
            logger.error(f"Error adding frame to buffer: {e}")
    
    async def start_recording(
        self,
        track_id: int,
        detection_type: str,
        confidence: float,
        bbox: Dict[str, float]
    ):
        """
        Start recording a clip for a detected object
        
        Args:
            track_id: Track ID of detected object
            detection_type: Type of detection (person, car, etc.)
            confidence: Detection confidence
            bbox: Bounding box coordinates
        """
        # Don't start if already recording this track
        if track_id in self.active_recordings:
            return
        
        # Determine severity based on detection type and confidence
        severity = self._calculate_severity(detection_type, confidence)
        
        # Create temp file for clip
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        temp_file = self.temp_dir / f"{self.camera_id}_track{track_id}_{timestamp}.mp4"
        
        # Validate buffer has frames
        if len(self.frame_buffer) == 0:
            logger.warning("Frame buffer empty, cannot start recording")
            return
        
        # Validate first frame
        first_frame = self.frame_buffer[0]['frame']
        if first_frame is None or first_frame.size == 0:
            logger.warning("First frame in buffer is invalid")
            return
        
        # Get and validate frame dimensions
        try:
            frame_height, frame_width = first_frame.shape[:2]
            
            # Validate dimensions are reasonable
            if frame_width <= 0 or frame_height <= 0:
                logger.error(f"Invalid frame dimensions: {frame_width}x{frame_height}")
                return
            
            if frame_width > 4096 or frame_height > 4096:
                logger.warning(f"Frame dimensions very large: {frame_width}x{frame_height}")
            
            logger.info(f"Starting recording with dimensions: {frame_width}x{frame_height}")
            
        except Exception as e:
            logger.error(f"Error getting frame dimensions: {e}")
            return
        
        # Initialize video writer with H.264 codec for better browser compatibility
        # Try different codecs in order of preference
        codecs = [
            ('avc1', cv2.VideoWriter_fourcc(*'avc1')),  # H.264 - best browser support
            ('H264', cv2.VideoWriter_fourcc(*'H264')),  # H.264 alternative
            ('X264', cv2.VideoWriter_fourcc(*'X264')),  # H.264 alternative
            ('mp4v', cv2.VideoWriter_fourcc(*'mp4v')),  # MPEG-4 fallback
        ]
        
        video_writer = None
        for codec_name, fourcc in codecs:
            video_writer = cv2.VideoWriter(
                str(temp_file),
                fourcc,
                self.fps,
                (frame_width, frame_height)
            )
            if video_writer.isOpened():
                logger.info(f"Using codec: {codec_name}")
                break
            else:
                video_writer.release()
        
        if not video_writer or not video_writer.isOpened():
            logger.error(f"Failed to open video writer for {temp_file}")
            if video_writer:
                video_writer.release()
            return
        
        # Write buffered frames (pre-detection) with validation
        frames_written = 0
        for buffered_frame in self.frame_buffer:
            frame = buffered_frame['frame']
            
            # Validate each frame before writing
            if frame is None or frame.size == 0:
                logger.warning("Skipping invalid frame in buffer")
                continue
            
            # Validate frame dimensions match
            if frame.shape[:2] != (frame_height, frame_width):
                logger.warning(f"Frame dimension mismatch: expected {frame_width}x{frame_height}, got {frame.shape[1]}x{frame.shape[0]}")
                continue
            
            try:
                video_writer.write(frame)
                frames_written += 1
            except Exception as e:
                logger.error(f"Error writing frame to video: {e}")
                continue
        
        if frames_written == 0:
            logger.error("No frames were written to video, aborting recording")
            video_writer.release()
            try:
                temp_file.unlink()
            except:
                pass
            return
        
        logger.info(f"Wrote {frames_written} buffered frames")
        
        # Store recording info
        self.active_recordings[track_id] = {
            'video_writer': video_writer,
            'temp_file': temp_file,
            'detection_type': detection_type,
            'confidence': confidence,
            'severity': severity,
            'start_time': datetime.utcnow(),
            'frame_count': len(self.frame_buffer),
            'bbox': bbox
        }
        
        logger.info(f"Started recording for track {track_id} ({detection_type})")
        
        # Save alert to Firebase
        await firebase_service.save_alert(
            camera_id=self.camera_id,
            camera_name=self.camera_name,
            zone=self.zone,
            detection_type=detection_type,
            track_id=track_id,
            confidence=confidence,
            severity=severity,
            metadata={'bbox': bbox}
        )
    
    async def add_frame_to_recording(self, track_id: int, frame: np.ndarray):
        """Add frame to active recording with validation"""
        if track_id not in self.active_recordings:
            return
        
        # Validate frame
        if frame is None or frame.size == 0:
            logger.warning(f"Invalid frame for track {track_id}, skipping")
            return
        
        recording = self.active_recordings[track_id]
        video_writer = recording['video_writer']
        
        # Validate video writer is still open
        if not video_writer or not video_writer.isOpened():
            logger.error(f"Video writer closed for track {track_id}")
            await self.stop_recording(track_id)
            return
        
        # Write frame with error handling
        try:
            video_writer.write(frame)
            recording['frame_count'] += 1
        except Exception as e:
            logger.error(f"Error writing frame for track {track_id}: {e}")
            await self.stop_recording(track_id)
            return
        
        # Check if recording duration reached
        elapsed = (datetime.utcnow() - recording['start_time']).total_seconds()
        if elapsed >= self.clip_duration:
            await self.stop_recording(track_id)
    
    async def stop_recording(self, track_id: int):
        """Stop recording and upload clip with validation"""
        if track_id not in self.active_recordings:
            return
        
        recording = self.active_recordings[track_id]
        video_writer = recording['video_writer']
        temp_file = recording['temp_file']
        frame_count = recording['frame_count']
        
        # Release video writer
        try:
            if video_writer and video_writer.isOpened():
                video_writer.release()
        except Exception as e:
            logger.error(f"Error releasing video writer: {e}")
        
        # Calculate actual duration
        duration = (datetime.utcnow() - recording['start_time']).total_seconds()
        
        logger.info(f"Stopped recording for track {track_id} - Duration: {duration:.2f}s, Frames: {frame_count}")
        
        # Validate clip before uploading
        should_upload = True
        
        # Check if file exists and has content
        if not temp_file.exists():
            logger.error(f"Video file does not exist: {temp_file}")
            should_upload = False
        elif temp_file.stat().st_size == 0:
            logger.error(f"Video file is empty: {temp_file}")
            should_upload = False
        elif temp_file.stat().st_size < 1024:  # Less than 1KB
            logger.warning(f"Video file is very small ({temp_file.stat().st_size} bytes): {temp_file}")
            should_upload = False
        
        # Check minimum frame count
        if frame_count < 10:
            logger.warning(f"Too few frames recorded ({frame_count}), skipping upload")
            should_upload = False
        
        # Check minimum duration
        if duration < 0.5:
            logger.warning(f"Recording too short ({duration:.2f}s), skipping upload")
            should_upload = False
        
        # Upload to Firebase only if valid
        if should_upload:
            try:
                logger.info(f"Uploading clip: {temp_file.name} ({temp_file.stat().st_size} bytes)")
                
                result = await firebase_service.upload_clip(
                    video_path=str(temp_file),
                    camera_id=self.camera_id,
                    track_id=track_id,
                    detection_type=recording['detection_type'],
                    confidence=recording['confidence'],
                    duration=duration,
                    severity=recording['severity']
                )
                
                if result:
                    logger.info(f"✅ Clip uploaded successfully: {result['clip_id']}")
                    logger.info(f"   URL: {result['download_url']}")
                else:
                    logger.error("Failed to upload clip - no result returned")
                    
            except Exception as e:
                logger.error(f"❌ Error uploading clip: {e}", exc_info=True)
        else:
            logger.warning(f"Skipping upload for invalid clip: {temp_file}")
        
        # Clean up temp file
        try:
            if temp_file.exists():
                temp_file.unlink()
                logger.debug(f"Deleted temp file: {temp_file}")
        except Exception as e:
            logger.warning(f"Failed to delete temp file: {e}")
        
        # Remove from active recordings
        del self.active_recordings[track_id]
    
    def _calculate_severity(self, detection_type: str, confidence: float) -> str:
        """Calculate severity based on detection type and confidence"""
        # High severity for persons with high confidence
        if detection_type == 'person' and confidence >= 0.8:
            return 'high'
        
        # Medium severity for persons with medium confidence or vehicles
        if detection_type == 'person' or detection_type in ['car', 'truck', 'bus']:
            return 'medium'
        
        # Low severity for everything else
        return 'low'
    
    async def update_recordings(self, current_frame: np.ndarray, active_tracks: List[int]):
        """
        Update all active recordings
        
        Args:
            current_frame: Current frame
            active_tracks: List of currently active track IDs (includes recently seen tracks)
        """
        # Add frame to ALL recordings that are still active
        # This includes tracks currently visible AND tracks that were recently visible
        for track_id in list(self.active_recordings.keys()):
            # Always add frame to maintain continuous recording
            # Even if track temporarily disappears, we keep recording
            await self.add_frame_to_recording(track_id, current_frame)
        
        # Only stop recordings for tracks that are completely inactive
        # (not in active_tracks list, which includes recently seen tracks)
        inactive_tracks = set(self.active_recordings.keys()) - set(active_tracks)
        for track_id in inactive_tracks:
            logger.info(f"Track {track_id} no longer active, stopping recording")
            await self.stop_recording(track_id)
    
    async def cleanup(self):
        """Clean up all active recordings"""
        for track_id in list(self.active_recordings.keys()):
            await self.stop_recording(track_id)
        
        logger.info(f"ClipRecorder cleanup complete for {self.camera_name}")
