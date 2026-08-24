import cv2
import numpy as np
import time
import base64
import os
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Callable, Optional
from backend.ocr_engine import OCREngine
from backend.config import OUTPUT_DIR

try:
    import imageio_ffmpeg
    FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG_EXE = "ffmpeg"


def get_video_info(video_path: str) -> Dict[str, Any]:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    duration = total_frames / fps if fps > 0 else 0
    cap.release()
    return {
        "fps": round(fps, 2),
        "total_frames": total_frames,
        "width": width,
        "height": height,
        "duration": round(duration, 2)
    }


def apply_redaction(
    frame: np.ndarray,
    rect: tuple,
    redaction_type: str = "blur",
    strength: int = 35,
    padding: int = 8
) -> np.ndarray:
    h, w, _ = frame.shape
    xmin, ymin, xmax, ymax = rect
    xmin = max(0, int(xmin - padding))
    ymin = max(0, int(ymin - padding))
    xmax = min(w, int(xmax + padding))
    ymax = min(h, int(ymax + padding))

    if xmax <= xmin or ymax <= ymin:
        return frame

    roi = frame[ymin:ymax, xmin:xmax]
    roi_h, roi_w = roi.shape[:2]
    if roi_h == 0 or roi_w == 0:
        return frame

    if redaction_type == "blur":
        k = max(3, int(strength * 1.5))
        if k % 2 == 0:
            k += 1
        blurred = cv2.GaussianBlur(roi, (k, k), 0)
        if strength > 50:
            blurred = cv2.GaussianBlur(blurred, (k, k), 0)
        frame[ymin:ymax, xmin:xmax] = blurred
    elif redaction_type == "pixelate":
        factor = max(0.02, (100 - strength) / 500.0)
        small_w = max(1, int(roi_w * factor))
        small_h = max(1, int(roi_h * factor))
        small = cv2.resize(roi, (small_w, small_h), interpolation=cv2.INTER_LINEAR)
        frame[ymin:ymax, xmin:xmax] = cv2.resize(small, (roi_w, roi_h), interpolation=cv2.INTER_NEAREST)
    elif redaction_type == "solid":
        cv2.rectangle(frame, (xmin, ymin), (xmax, ymax), (20, 20, 20), -1)

    return frame


def frame_to_base64_jpeg(frame: np.ndarray, quality: int = 85) -> str:
    encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), quality]
    _, buffer = cv2.imencode('.jpg', frame, encode_param)
    return f"data:image/jpeg;base64,{base64.b64encode(buffer).decode('utf-8')}"


class ActiveTrack:
    def __init__(self, rect: tuple, frame: np.ndarray, text: str):
        self.rect = rect
        self.text = text
        self.missed_frames = 0
        h, w = frame.shape[:2]
        xmin, ymin, xmax, ymax = rect
        xmin, ymin = max(0, xmin), max(0, ymin)
        xmax, ymax = min(w, xmax), min(h, ymax)
        self.template = frame[ymin:ymax, xmin:xmax].copy()
        self.width = xmax - xmin
        self.height = ymax - ymin

    def track_in_frame(self, frame: np.ndarray, search_pad: int = 40) -> bool:
        if self.template is None or self.template.size == 0:
            return False
        h, w = frame.shape[:2]
        cur_xmin, cur_ymin, cur_xmax, cur_ymax = self.rect
        s_xmin = max(0, cur_xmin - search_pad)
        s_ymin = max(0, cur_ymin - search_pad)
        s_xmax = min(w, cur_xmax + search_pad)
        s_ymax = min(h, cur_ymax + search_pad)
        search_roi = frame[s_ymin:s_ymax, s_xmin:s_xmax]
        t_h, t_w = self.template.shape[:2]
        if search_roi.shape[0] < t_h or search_roi.shape[1] < t_w:
            self.missed_frames += 1
            return False
        res = cv2.matchTemplate(search_roi, self.template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= 0.58:
            new_xmin = s_xmin + max_loc[0]
            new_ymin = s_ymin + max_loc[1]
            self.rect = (new_xmin, new_ymin, new_xmin + self.width, new_ymin + self.height)
            self.missed_frames = 0
            if max_val > 0.85:
                updated_patch = frame[new_ymin:new_ymin+self.height, new_xmin:new_xmin+self.width]
                if updated_patch.shape == self.template.shape:
                    self.template = cv2.addWeighted(self.template, 0.7, updated_patch, 0.3, 0)
            return True
        else:
            self.missed_frames += 1
            return False


def scan_preview(
    video_path: str,
    targets: List[str],
    ocr_engine: OCREngine,
    sample_count: int = 6,
    fuzzy: bool = True,
    fuzzy_threshold: int = 75,
    auto_emails: bool = False,
    auto_phones: bool = False,
    padding: int = 8
) -> Dict[str, Any]:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= 0:
        cap.release()
        raise ValueError("Video has 0 frames")

    step = max(1, total_frames // (sample_count + 1))
    sample_indices = [min(total_frames - 1, step * (i + 1)) for i in range(sample_count)]
    previews = []
    total_matches_found = 0
    unique_texts = set()

    for f_idx in sample_indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
        ret, frame = cap.read()
        if not ret or frame is None:
            continue
        timestamp_sec = round(f_idx / fps, 2)
        detections = ocr_engine.detect_text_boxes(frame, max_width=960)
        matches = ocr_engine.match_targets(
            detections,
            targets=targets,
            fuzzy=fuzzy,
            fuzzy_threshold=fuzzy_threshold,
            auto_emails=auto_emails,
            auto_phones=auto_phones
        )
        preview_frame = frame.copy()
        for m in matches:
            xmin, ymin, xmax, ymax = m["rect"]
            xmin = max(0, xmin - padding)
            ymin = max(0, ymin - padding)
            xmax = min(frame.shape[1], xmax + padding)
            ymax = min(frame.shape[0], ymax + padding)
            overlay = preview_frame.copy()
            cv2.rectangle(overlay, (xmin, ymin), (xmax, ymax), (0, 0, 230), -1)
            cv2.addWeighted(overlay, 0.4, preview_frame, 0.6, 0, preview_frame)
            cv2.rectangle(preview_frame, (xmin, ymin), (xmax, ymax), (0, 0, 255), 2)
            label = m["text"][:25]
            cv2.putText(preview_frame, label, (xmin, max(18, ymin - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
            total_matches_found += 1
            unique_texts.add(m["text"])

        disp_h, disp_w = preview_frame.shape[:2]
        if disp_w > 960:
            scale = 960 / disp_w
            preview_frame = cv2.resize(preview_frame, (960, int(disp_h * scale)))

        b64_img = frame_to_base64_jpeg(preview_frame)
        previews.append({
            "frame_index": f_idx,
            "timestamp": timestamp_sec,
            "image": b64_img,
            "matches_count": len(matches),
            "matched_texts": [m["text"] for m in matches]
        })
    cap.release()
    return {
        "samples": previews,
        "total_matches_in_preview": total_matches_found,
        "unique_detected_words": list(unique_texts)
    }


def redact_video(
    video_path: str,
    output_path: str,
    targets: List[str],
    ocr_engine: OCREngine,
    redaction_type: str = "blur",
    strength: int = 35,
    padding: int = 8,
    ocr_interval: int = 15,
    fuzzy: bool = True,
    fuzzy_threshold: int = 75,
    auto_emails: bool = False,
    auto_phones: bool = False,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None
) -> str:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    ffmpeg_cmd = [
        FFMPEG_EXE, "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{width}x{height}", "-pix_fmt", "bgr24", "-r", str(fps), "-i", "-",
        "-i", video_path, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-map", "0:v:0", "-map", "1:a:0?",
        "-shortest", output_path
    ]
    use_pipe = True
    proc = None
    try:
        proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            bufsize=10**7
        )
    except Exception:
        use_pipe = False

    temp_no_audio = None
    out = None
    if not use_pipe or proc is None or proc.stdin is None:
        use_pipe = False
        temp_no_audio = str(Path(output_path).with_suffix(".temp.mp4"))
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(temp_no_audio, fourcc, fps, (width, height))

    active_tracks: List[ActiveTrack] = []
    frame_idx = 0
    start_time = time.time()
    prev_small_gray = None
    scene_cut_threshold = 28.0

    try:
        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            small_gray = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (160, 90))
            is_scene_cut = False
            if prev_small_gray is not None:
                diff = np.mean(cv2.absdiff(small_gray, prev_small_gray))
                if diff > scene_cut_threshold:
                    is_scene_cut = True
                    active_tracks.clear()

            is_keyframe = (frame_idx % ocr_interval == 0) or is_scene_cut
            if is_keyframe:
                detections = ocr_engine.detect_text_boxes(frame, max_width=960)
                matches = ocr_engine.match_targets(
                    detections,
                    targets=targets,
                    fuzzy=fuzzy,
                    fuzzy_threshold=fuzzy_threshold,
                    auto_emails=auto_emails,
                    auto_phones=auto_phones
                )
                active_tracks = [ActiveTrack(m["rect"], frame, m["text"]) for m in matches]
            else:
                active_tracks = [t for t in active_tracks if t.track_in_frame(frame)]

            prev_small_gray = small_gray
            for track in active_tracks:
                frame = apply_redaction(
                    frame, track.rect,
                    redaction_type=redaction_type,
                    strength=strength,
                    padding=padding
                )

            if use_pipe and proc and proc.stdin:
                proc.stdin.write(frame.tobytes())
            elif out:
                out.write(frame)

            frame_idx += 1
            if progress_callback and (frame_idx % 10 == 0 or frame_idx == total_frames):
                elapsed = time.time() - start_time
                fps_processing = frame_idx / elapsed if elapsed > 0 else 1.0
                remaining_frames = total_frames - frame_idx
                eta_seconds = remaining_frames / fps_processing if fps_processing > 0 else 0
                pct = min(99, int((frame_idx / total_frames) * 100))
                progress_callback({
                    "frame": frame_idx,
                    "total_frames": total_frames,
                    "progress": pct,
                    "fps_processing": round(fps_processing, 1),
                    "eta_seconds": int(eta_seconds),
                    "status": "processing"
                })
    finally:
        cap.release()
        if use_pipe and proc and proc.stdin:
            proc.stdin.close()
            proc.wait()
        elif out:
            out.release()

    if not use_pipe and temp_no_audio and os.path.exists(temp_no_audio):
        try:
            cmd = [
                FFMPEG_EXE, "-y", "-i", temp_no_audio, "-i", video_path,
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "copy", "-map", "0:v:0", "-map", "1:a:0?", "-shortest", output_path
            ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(temp_no_audio):
                os.remove(temp_no_audio)
        except Exception:
            if os.path.exists(output_path):
                os.remove(output_path)
            os.rename(temp_no_audio, output_path)

    if progress_callback:
        progress_callback({
            "frame": total_frames,
            "total_frames": total_frames,
            "progress": 100,
            "fps_processing": 0,
            "eta_seconds": 0,
            "status": "completed",
            "output_path": output_path
        })

    return output_path
