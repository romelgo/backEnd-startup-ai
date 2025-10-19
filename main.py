"""
SecureView AI Backend
YOLO v11 Detection Service with FastAPI
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from contextlib import asynccontextmanager
import asyncio
import json
from typing import Dict, List
import logging

from app.config import settings
from app.services.detection_service import DetectionService
from app.services.camera_manager import CameraManager
from app.models.schemas import CameraInfo, DetectionResult, AlertCreate

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global instances
detection_service: DetectionService = None
camera_manager: CameraManager = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    global detection_service, camera_manager
    
    logger.info("Starting SecureView AI Backend...")
    
    # Initialize services
    detection_service = DetectionService()
    camera_manager = CameraManager(detection_service)
    
    # Start camera processing
    await camera_manager.start_all_cameras()
    
    logger.info("Backend started successfully!")
    
    yield
    
    # Cleanup
    logger.info("Shutting down...")
    await camera_manager.stop_all_cameras()
    logger.info("Backend stopped.")


# Create FastAPI app
app = FastAPI(
    title="SecureView AI Backend",
    description="YOLO v11 Object Detection and Tracking Service",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
from app.routes import clips
app.include_router(clips.router)


# WebSocket connection manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, camera_id: str):
        await websocket.accept()
        if camera_id not in self.active_connections:
            self.active_connections[camera_id] = []
        self.active_connections[camera_id].append(websocket)
        logger.info(f"Client connected to camera {camera_id}")
    
    def disconnect(self, websocket: WebSocket, camera_id: str):
        if camera_id in self.active_connections:
            self.active_connections[camera_id].remove(websocket)
            logger.info(f"Client disconnected from camera {camera_id}")
    
    async def broadcast(self, camera_id: str, message: dict):
        if camera_id in self.active_connections:
            disconnected = []
            for connection in self.active_connections[camera_id]:
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.error(f"Error broadcasting to client: {e}")
                    disconnected.append(connection)
            
            # Remove disconnected clients
            for conn in disconnected:
                self.active_connections[camera_id].remove(conn)


manager = ConnectionManager()


# API Routes

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "online",
        "service": "SecureView AI Backend",
        "version": "1.0.0",
        "model": settings.YOLO_MODEL
    }


@app.get("/api/cameras", response_model=List[CameraInfo])
async def get_cameras():
    """Get all configured cameras"""
    return camera_manager.get_cameras_info()


@app.get("/api/cameras/{camera_id}")
async def get_camera(camera_id: str):
    """Get specific camera info"""
    camera = camera_manager.get_camera(camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


@app.get("/api/cameras/{camera_id}/detections")
async def get_camera_detections(camera_id: str):
    """Get current detections for a camera"""
    detections = camera_manager.get_detections(camera_id)
    if detections is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    return {"camera_id": camera_id, "detections": detections}


@app.websocket("/ws/camera/{camera_id}")
async def websocket_camera(websocket: WebSocket, camera_id: str):
    """WebSocket endpoint for real-time camera detections"""
    await manager.connect(websocket, camera_id)
    
    try:
        # Subscribe to camera updates
        camera_manager.subscribe_camera(camera_id, lambda data: 
            asyncio.create_task(manager.broadcast(camera_id, data))
        )
        
        # Keep connection alive
        while True:
            try:
                # Wait for client messages (ping/pong)
                data = await websocket.receive_text()
                if data == "ping":
                    await websocket.send_text("pong")
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"WebSocket error: {e}")
                break
    
    finally:
        manager.disconnect(websocket, camera_id)
        camera_manager.unsubscribe_camera(camera_id)


@app.get("/api/cameras/{camera_id}/stream")
async def stream_camera(camera_id: str):
    """Stream camera feed with detections (MJPEG)"""
    camera = camera_manager.get_camera(camera_id)
    if not camera:
        raise HTTPException(status_code=404, detail="Camera not found")
    
    async def generate():
        while True:
            frame = camera_manager.get_frame(camera_id)
            if frame is not None:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
            await asyncio.sleep(0.033)  # ~30 FPS
    
    return StreamingResponse(
        generate(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@app.post("/api/cameras/{camera_id}/start")
async def start_camera(camera_id: str):
    """Start a specific camera"""
    success = await camera_manager.start_camera(camera_id)
    if not success:
        raise HTTPException(status_code=404, detail="Camera not found")
    return {"status": "started", "camera_id": camera_id}


@app.post("/api/cameras/{camera_id}/stop")
async def stop_camera(camera_id: str):
    """Stop a specific camera"""
    success = await camera_manager.stop_camera(camera_id)
    if not success:
        raise HTTPException(status_code=404, detail="Camera not found")
    return {"status": "stopped", "camera_id": camera_id}


@app.get("/api/stats")
async def get_stats():
    """Get system statistics"""
    return camera_manager.get_stats()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info"
    )
