import os
import uuid
import threading
from pathlib import Path
from typing import List, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from backend.config import UPLOAD_DIR, OUTPUT_DIR, FRONTEND_DIR
from backend.ocr_engine import OCREngine
from backend.video_processor import get_video_info, scan_preview, redact_video

app = FastAPI(title="Video Text Redactor API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

ocr_engine = OCREngine(languages=['en'])
tasks_db = {}


class ScanRequest(BaseModel):
    file_id: str
    targets: List[str]
    sample_count: int = 6
    fuzzy: bool = True
    fuzzy_threshold: int = 75
    auto_emails: bool = False
    auto_phones: bool = False
    padding: int = 8


class ProcessRequest(BaseModel):
    file_id: str
    targets: List[str]
    redaction_type: str = "blur"
    strength: int = 35
    padding: int = 8
    ocr_interval: int = 15
    fuzzy: bool = True
    fuzzy_threshold: int = 75
    auto_emails: bool = False
    auto_phones: bool = False


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    if ext not in [".mp4", ".mov", ".avi", ".mkv", ".webm"]:
        raise HTTPException(status_code=400, detail="Invalid video format. Supported: MP4, MOV, AVI, MKV, WebM.")
    file_id = str(uuid.uuid4())
    saved_path = UPLOAD_DIR / f"{file_id}{ext}"
    with open(saved_path, "wb") as f:
        content = await file.read()
        f.write(content)
    try:
        info = get_video_info(str(saved_path))
    except Exception as e:
        if saved_path.exists():
            saved_path.unlink()
        raise HTTPException(status_code=400, detail=f"Failed to read video file: {str(e)}")
    return {
        "file_id": file_id,
        "filename": file.filename,
        "path": str(saved_path),
        **info
    }


@app.get("/api/video/{file_id}")
async def get_raw_video(file_id: str):
    matches = list(UPLOAD_DIR.glob(f"{file_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="Video not found")
    return FileResponse(matches[0])


@app.post("/api/scan")
async def scan_video(req: ScanRequest):
    matches = list(UPLOAD_DIR.glob(f"{req.file_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="Video not found")
    try:
        results = scan_preview(
            video_path=str(matches[0]),
            targets=req.targets,
            ocr_engine=ocr_engine,
            sample_count=req.sample_count,
            fuzzy=req.fuzzy,
            fuzzy_threshold=req.fuzzy_threshold,
            auto_emails=req.auto_emails,
            auto_phones=req.auto_phones,
            padding=req.padding
        )
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def run_redaction_background(task_id: str, video_path: str, output_path: str, req: ProcessRequest):
    def update_progress(prog_data):
        tasks_db[task_id].update(prog_data)

    try:
        tasks_db[task_id]["status"] = "processing"
        redact_video(
            video_path=video_path,
            output_path=output_path,
            targets=req.targets,
            ocr_engine=ocr_engine,
            redaction_type=req.redaction_type,
            strength=req.strength,
            padding=req.padding,
            ocr_interval=req.ocr_interval,
            fuzzy=req.fuzzy,
            fuzzy_threshold=req.fuzzy_threshold,
            auto_emails=req.auto_emails,
            auto_phones=req.auto_phones,
            progress_callback=update_progress
        )
    except Exception as e:
        tasks_db[task_id]["status"] = "error"
        tasks_db[task_id]["error"] = str(e)


@app.post("/api/process")
async def process_video(req: ProcessRequest, bg_tasks: BackgroundTasks):
    matches = list(UPLOAD_DIR.glob(f"{req.file_id}.*"))
    if not matches:
        raise HTTPException(status_code=404, detail="Video not found")
    video_path = str(matches[0])
    task_id = str(uuid.uuid4())
    output_filename = f"redacted_{task_id}.mp4"
    output_path = str(OUTPUT_DIR / output_filename)

    tasks_db[task_id] = {
        "status": "queued",
        "progress": 0,
        "frame": 0,
        "total_frames": 0,
        "eta_seconds": 0,
        "output_filename": output_filename,
        "output_path": output_path
    }

    t = threading.Thread(
        target=run_redaction_background,
        args=(task_id, video_path, output_path, req)
    )
    t.daemon = True
    t.start()

    return {"task_id": task_id, "status": "queued"}


@app.get("/api/progress/{task_id}")
async def get_progress(task_id: str):
    if task_id not in tasks_db:
        raise HTTPException(status_code=404, detail="Task not found")
    return tasks_db[task_id]


@app.get("/api/download/{task_id}")
async def download_processed_video(task_id: str):
    if task_id not in tasks_db:
        raise HTTPException(status_code=404, detail="Task not found")
    task_data = tasks_db[task_id]
    if task_data.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Processing not completed yet")
    output_path = task_data.get("output_path")
    if not os.path.exists(output_path):
        raise HTTPException(status_code=404, detail="Output file missing")
    return FileResponse(
        output_path,
        media_type="video/mp4",
        filename=task_data.get("output_filename", "redacted.mp4")
    )


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
async def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")
