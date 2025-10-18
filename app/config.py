"""
Configuration settings for the backend
"""

from pydantic_settings import BaseSettings
from typing import List, Union
from pydantic import field_validator


class Settings(BaseSettings):
    """Application settings"""
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = True
    
    # YOLO Model
    YOLO_MODEL: str = "yolov8n.pt"  # Will auto-download if not present
    CONFIDENCE_THRESHOLD: float = 0.5
    IOU_THRESHOLD: float = 0.45
    
    # Tracking
    TRACKER_TYPE: str = "bytetrack"
    MAX_AGE: int = 30
    TRACK_TRAIL_LENGTH: int = 30  # Number of points in tracking trail
    
    # Camera URLs
    CAMERA_1_URL: str = "https://youtu.be/qHW8srS0ylo"
    CAMERA_2_URL: str = "https://youtu.be/57w2gYXjRic"
    CAMERA_3_URL: str = "https://youtu.be/VSiQ7BLkZHw"
    CAMERA_4_URL: str = "https://youtu.be/qHW8srS0ylo"
    
    # Firebase
    FIREBASE_CREDENTIALS_PATH: str = "./firebase-credentials.json"
    
    # CORS - can be a comma-separated string or list
    ALLOWED_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000"
    ]
    
    @field_validator('ALLOWED_ORIGINS', mode='before')
    @classmethod
    def parse_allowed_origins(cls, v):
        if isinstance(v, str):
            # Split by comma if it's a string
            return [origin.strip() for origin in v.split(',')]
        return v
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
