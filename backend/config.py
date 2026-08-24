import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
FRONTEND_DIR = BASE_DIR / "frontend"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_OCR_LANGUAGES = ['en']
DEFAULT_FUZZY_THRESHOLD = 80
DEFAULT_BLUR_STRENGTH = 35
DEFAULT_PADDING = 8
