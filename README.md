# SecureView AI Backend

Backend service with YOLO v11 object detection and ByteTrack tracking.

## Features

- **YOLO v11**: State-of-the-art object detection
- **ByteTrack**: Multi-object tracking with persistent IDs
- **FastAPI**: High-performance async API
- **WebSocket**: Real-time detection streaming
- **YouTube Streams**: Process live YouTube feeds
- **Multi-Camera**: Handle multiple cameras simultaneously

## Installation

### 1. Create Virtual Environment

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

This will install:
- YOLO v11 (ultralytics)
- FastAPI
- OpenCV
- ByteTrack (via supervision)
- yt-dlp for YouTube streams

### 3. Configure Environment

```bash
cp .env.example .env
```

Edit `.env` with your settings.

## Running the Server

### Development Mode

```bash
python main.py
```

Or with uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Production Mode

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

## API Endpoints

### REST API

- `GET /` - Health check
- `GET /api/cameras` - List all cameras
- `GET /api/cameras/{camera_id}` - Get camera info
- `GET /api/cameras/{camera_id}/detections` - Get current detections
- `GET /api/cameras/{camera_id}/stream` - MJPEG stream with detections
- `POST /api/cameras/{camera_id}/start` - Start camera
- `POST /api/cameras/{camera_id}/stop` - Stop camera
- `GET /api/stats` - System statistics

### WebSocket

- `WS /ws/camera/{camera_id}` - Real-time detection updates

Example WebSocket client:

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/camera/camera-1');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log('Detections:', data.detections);
};
```

## Detection Response Format

```json
{
  "camera_id": "camera-1",
  "timestamp": "2025-10-17T01:30:00",
  "detections": [
    {
      "track_id": 1,
      "class_name": "person",
      "confidence": 0.95,
      "bbox": {
        "x": 100,
        "y": 200,
        "width": 150,
        "height": 300
      }
    }
  ],
  "fps": 28.5
}
```

## Supported Object Classes

- **Persons**: person
- **Vehicles**: car, truck, bus, motorcycle, bicycle
- **Animals**: dog, cat, horse, sheep, cow, elephant, bear, zebra, giraffe

## Configuration

### YOLO Model

Default: `yolov8n.pt` (nano - fastest)

Options:
- `yolov8n.pt` - Nano (fastest, less accurate)
- `yolov8s.pt` - Small
- `yolov8m.pt` - Medium
- `yolov8l.pt` - Large
- `yolov8x.pt` - Extra Large (slowest, most accurate)

Change in `.env`:
```env
YOLO_MODEL=yolov8m.pt
```

### Detection Thresholds

```env
CONFIDENCE_THRESHOLD=0.5  # Minimum confidence (0-1)
IOU_THRESHOLD=0.45        # IoU threshold for NMS
```

### Tracking

```env
TRACKER_TYPE=bytetrack
MAX_AGE=30  # Frames to keep track alive
```

## Performance

### Hardware Requirements

**Minimum**:
- CPU: 4 cores
- RAM: 8 GB
- GPU: Not required (CPU mode)

**Recommended**:
- CPU: 8+ cores
- RAM: 16 GB
- GPU: NVIDIA GPU with CUDA support

### Expected Performance

With `yolov8n.pt`:
- CPU: 15-25 FPS per camera
- GPU: 60-100 FPS per camera

With `yolov8m.pt`:
- CPU: 8-15 FPS per camera
- GPU: 40-60 FPS per camera

## GPU Support

To enable GPU acceleration:

1. Install CUDA Toolkit (11.8 or 12.x)
2. Install PyTorch with CUDA:

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118
```

3. Verify GPU is detected:

```python
import torch
print(torch.cuda.is_available())  # Should print True
```

## Troubleshooting

### YOLO Model Not Found

The model will auto-download on first run. If download fails:

```bash
# Manual download
wget https://github.com/ultralytics/assets/releases/download/v0.0.0/yolov8n.pt
```

### YouTube Stream Errors

If YouTube streams fail:

1. Update yt-dlp:
```bash
pip install --upgrade yt-dlp
```

2. Check if video is available and not geo-restricted

### Low FPS

1. Use smaller YOLO model (`yolov8n.pt`)
2. Reduce frame resolution in `camera_manager.py`
3. Enable GPU acceleration
4. Reduce number of simultaneous cameras

### Memory Issues

1. Reduce number of cameras
2. Lower frame resolution
3. Use smaller YOLO model
4. Increase system RAM

## Development

### Project Structure

```
backend/
├── main.py                 # FastAPI application
├── app/
│   ├── config.py          # Configuration
│   ├── models/
│   │   └── schemas.py     # Pydantic models
│   └── services/
│       ├── detection_service.py   # YOLO detection
│       └── camera_manager.py      # Camera handling
├── requirements.txt
└── .env
```

### Adding New Features

1. **New Detection Class**: Edit `target_classes` in `detection_service.py`
2. **Custom Tracker**: Modify tracker config in `detect_and_track()`
3. **New Camera Source**: Add to `camera_manager.py`

## Testing

Test the API:

```bash
# Health check
curl http://localhost:8000/

# Get cameras
curl http://localhost:8000/api/cameras

# Get detections
curl http://localhost:8000/api/cameras/camera-1/detections

# System stats
curl http://localhost:8000/api/stats
```

## Docker Support (Optional)

Create `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Expose port
EXPOSE 8000

# Run application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Build and run:

```bash
docker build -t secureview-backend .
docker run -p 8000:8000 secureview-backend
```

## License

Proprietary - SecureView AI

## Support

For issues or questions, contact the development team.
