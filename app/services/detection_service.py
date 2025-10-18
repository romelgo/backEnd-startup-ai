"""
YOLO v11 Detection Service with ByteTrack
"""

import cv2
import numpy as np
from ultralytics import YOLO
from typing import List, Tuple, Optional
import logging
from datetime import datetime

from app.config import settings
from app.models.schemas import Detection, BoundingBox

logger = logging.getLogger(__name__)


class DetectionService:
    """YOLO v11 object detection and tracking service"""
    
    def __init__(self):
        """Initialize YOLO model and tracker"""
        logger.info(f"Loading YOLO model: {settings.YOLO_MODEL}")
        
        try:
            # Load YOLO model (will auto-download if not present)
            self.model = YOLO(settings.YOLO_MODEL)
            
            # Classes we're interested in
            self.target_classes = {
                0: 'person',
                1: 'bicycle',
                2: 'car',
                3: 'motorcycle',
                5: 'bus',
                7: 'truck',
                15: 'cat',
                16: 'dog',
                17: 'horse',
                18: 'sheep',
                19: 'cow',
                20: 'elephant',
                21: 'bear',
                22: 'zebra',
                23: 'giraffe',
            }
            
            # Track history for drawing trails (track_id -> list of center points)
            self.track_history = {}
            self.max_trail_length = settings.TRACK_TRAIL_LENGTH  # Maximum number of points in trail
            
            logger.info("YOLO model loaded successfully")
            
        except Exception as e:
            logger.error(f"Error loading YOLO model: {e}")
            raise
    
    def detect_and_track(self, frame: np.ndarray) -> Tuple[List[Detection], np.ndarray]:
        """
        Detect and track objects in a frame
        
        Args:
            frame: Input frame (BGR format)
            
        Returns:
            Tuple of (detections list, annotated frame)
        """
        if frame is None or frame.size == 0:
            return [], frame
        
        try:
            # Run YOLO detection with tracking
            results = self.model.track(
                frame,
                conf=settings.CONFIDENCE_THRESHOLD,
                iou=settings.IOU_THRESHOLD,
                persist=True,  # Enable tracking
                tracker="bytetrack.yaml",  # Use ByteTrack
                classes=list(self.target_classes.keys()),  # Only detect target classes
                verbose=False
            )
            
            detections = []
            annotated_frame = frame.copy()
            
            if results and len(results) > 0:
                result = results[0]
                
                # Check if we have detections
                if result.boxes is not None and len(result.boxes) > 0:
                    boxes = result.boxes
                    
                    for i in range(len(boxes)):
                        # Get box data
                        box = boxes.xyxy[i].cpu().numpy()  # [x1, y1, x2, y2]
                        conf = float(boxes.conf[i].cpu().numpy())
                        cls = int(boxes.cls[i].cpu().numpy())
                        
                        # Get track ID if available
                        if boxes.id is not None:
                            track_id = int(boxes.id[i].cpu().numpy())
                        else:
                            track_id = i  # Fallback to index
                        
                        # Get class name
                        class_name = self.target_classes.get(cls, f"class_{cls}")
                        
                        # Create detection object
                        x1, y1, x2, y2 = box
                        detection = Detection(
                            track_id=track_id,
                            class_name=class_name,
                            confidence=conf,
                            bbox=BoundingBox(
                                x=float(x1),
                                y=float(y1),
                                width=float(x2 - x1),
                                height=float(y2 - y1)
                            )
                        )
                        detections.append(detection)
                        
                        # Update track history with center point
                        center_x = int((x1 + x2) / 2)
                        center_y = int((y1 + y2) / 2)
                        
                        if track_id not in self.track_history:
                            self.track_history[track_id] = []
                        
                        self.track_history[track_id].append((center_x, center_y))
                        
                        # Keep only last N points
                        if len(self.track_history[track_id]) > self.max_trail_length:
                            self.track_history[track_id].pop(0)
                        
                        # Draw on frame (with tracking trail)
                        annotated_frame = self._draw_detection(
                            annotated_frame, detection, self.track_history[track_id]
                        )
            
            return detections, annotated_frame
            
        except Exception as e:
            logger.error(f"Error in detection: {e}")
            return [], frame
    
    def _draw_detection(self, frame: np.ndarray, detection: Detection, track_points: List[Tuple[int, int]] = None) -> np.ndarray:
        """Draw detection on frame with tracking trail"""
        # Get bbox coordinates
        x1 = int(detection.bbox.x)
        y1 = int(detection.bbox.y)
        x2 = int(detection.bbox.x + detection.bbox.width)
        y2 = int(detection.bbox.y + detection.bbox.height)
        
        # Choose color based on class
        if detection.class_name == 'person':
            color = (0, 165, 255)  # Orange
        elif detection.class_name in ['car', 'truck', 'bus', 'motorcycle']:
            color = (255, 100, 0)  # Blue
        elif detection.class_name in ['dog', 'cat']:
            color = (0, 255, 100)  # Green
        else:
            color = (255, 255, 0)  # Cyan
        
        # Draw tracking trail (líneas de seguimiento)
        if track_points and len(track_points) > 1:
            # Draw lines connecting the track points
            for i in range(1, len(track_points)):
                # Calculate alpha (transparency) - older points are more transparent
                alpha = i / len(track_points)
                thickness = max(1, int(3 * alpha))
                
                # Draw line from previous point to current point
                cv2.line(
                    frame,
                    track_points[i - 1],
                    track_points[i],
                    color,
                    thickness
                )
            
            # Draw circles at track points for better visibility
            for i, point in enumerate(track_points):
                alpha = (i + 1) / len(track_points)
                radius = max(2, int(4 * alpha))
                cv2.circle(frame, point, radius, color, -1)
        
        # Draw bounding box
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        
        # Draw center point
        center_x = int((x1 + x2) / 2)
        center_y = int((y1 + y2) / 2)
        cv2.circle(frame, (center_x, center_y), 5, color, -1)
        
        # Prepare label
        label = f"{detection.class_name} #{detection.track_id} ({detection.confidence:.2f})"
        
        # Get label size
        (label_width, label_height), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2
        )
        
        # Draw label background
        cv2.rectangle(
            frame,
            (x1, y1 - label_height - baseline - 5),
            (x1 + label_width, y1),
            color,
            -1
        )
        
        # Draw label text
        cv2.putText(
            frame,
            label,
            (x1, y1 - baseline - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 0, 0),
            2
        )
        
        return frame
    
    def get_model_info(self) -> dict:
        """Get model information"""
        return {
            "model": settings.YOLO_MODEL,
            "confidence_threshold": settings.CONFIDENCE_THRESHOLD,
            "iou_threshold": settings.IOU_THRESHOLD,
            "tracker": settings.TRACKER_TYPE,
            "target_classes": list(self.target_classes.values())
        }
