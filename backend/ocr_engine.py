import re
import cv2
import numpy as np
from typing import List, Dict, Any, Tuple, Optional
from thefuzz import fuzz
import os
import sys
import warnings

warnings.filterwarnings("ignore", category=UserWarning)

if sys.platform.startswith('win'):
    os.environ["PYTHONIOENCODING"] = "utf-8"

cv2.setUseOptimized(True)
try:
    import torch
    num_cores = os.cpu_count() or 4
    torch.set_num_threads(num_cores)
    torch.set_grad_enabled(False)
except Exception:
    pass


class OCREngine:
    def __init__(self, languages: Optional[List[str]] = None):
        self.readers = {}
        self.languages = languages or ['en']

    def _get_reader(self):
        import easyocr
        key = 'en'
        if key not in self.readers:
            self.readers[key] = easyocr.Reader(self.languages, gpu=False, verbose=False)
        return self.readers[key]

    def detect_text_boxes(
        self,
        frame_bgr: np.ndarray,
        max_width: int = 960
    ) -> List[Dict[str, Any]]:
        h_orig, w_orig = frame_bgr.shape[:2]
        scale = 1.0
        if w_orig > max_width:
            scale = max_width / float(w_orig)
            new_w = max_width
            new_h = int(h_orig * scale)
            ocr_frame = cv2.resize(frame_bgr, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        else:
            ocr_frame = frame_bgr

        reader = self._get_reader()
        frame_rgb = cv2.cvtColor(ocr_frame, cv2.COLOR_BGR2RGB)

        try:
            import torch
            with torch.inference_mode():
                results = reader.readtext(
                    frame_rgb, batch_size=1, detail=1, paragraph=False,
                    canvas_size=max_width, mag_ratio=1.0,
                    text_threshold=0.6, low_text=0.4, link_threshold=0.4
                )
        except Exception:
            results = reader.readtext(
                frame_rgb, batch_size=1, detail=1, paragraph=False,
                canvas_size=max_width, mag_ratio=1.0
            )

        detections = []
        inv_scale = 1.0 / scale
        for bbox, text, conf in results:
            pts = np.array(bbox, dtype=np.float32)
            if scale != 1.0:
                pts[:, 0] *= inv_scale
                pts[:, 1] *= inv_scale
            xmin = max(0, int(np.min(pts[:, 0])))
            ymin = max(0, int(np.min(pts[:, 1])))
            xmax = min(w_orig, int(np.max(pts[:, 0])))
            ymax = min(h_orig, int(np.max(pts[:, 1])))
            detections.append({
                "bbox": pts.astype(np.int32).tolist(),
                "rect": (xmin, ymin, xmax, ymax),
                "text": text.strip(),
                "confidence": float(conf)
            })
        return detections

    def match_targets(
        self,
        detections: List[Dict[str, Any]],
        targets: List[str],
        fuzzy: bool = True,
        fuzzy_threshold: int = 75,
        auto_emails: bool = False,
        auto_phones: bool = False
    ) -> List[Dict[str, Any]]:
        matched = []
        cleaned_targets = [t.strip().lower() for t in targets if t.strip()]
        email_regex = re.compile(r'[\w\.-]+@[\w\.-]+\.\w+')
        phone_regex = re.compile(r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}')

        for det in detections:
            text = det["text"]
            text_lower = text.lower()
            is_match = False
            matched_reason = ""

            if auto_emails and email_regex.search(text):
                is_match = True
                matched_reason = "Email Pattern"
            elif auto_phones and phone_regex.search(text):
                is_match = True
                matched_reason = "Phone Pattern"

            if not is_match:
                for target in cleaned_targets:
                    if target in text_lower or text_lower in target:
                        is_match = True
                        matched_reason = f"Contains: {target}"
                        break
                    if fuzzy:
                        ratio = fuzz.partial_ratio(target, text_lower)
                        token_ratio = fuzz.token_set_ratio(target, text_lower)
                        if max(ratio, token_ratio) >= fuzzy_threshold:
                            is_match = True
                            matched_reason = f"Fuzzy match ({max(ratio, token_ratio)}%): {target}"
                            break

            if is_match:
                det_copy = dict(det)
                det_copy["match_reason"] = matched_reason
                matched.append(det_copy)

        return matched
