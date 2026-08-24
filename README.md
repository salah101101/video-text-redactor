# Video Text Redactor

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/FastAPI-0.110-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/OpenCV-4.9-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white" alt="OpenCV">
  <img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="MIT License">
  <img src="https://img.shields.io/badge/Privacy-100%25%20Local-success?style=for-the-badge" alt="Privacy First">
</p>

A local-first web application that automatically detects and redacts (blurs, pixelates, or blacks out) sensitive text, emails, and phone numbers from video files with zero cloud uploads.

<p align="center">
  <img src="1.jpg" alt="Video Text Redactor UI Preview" width="100%">
</p>

---

## Features

- **Frame-by-frame Sub-pixel Tracking**: Tracks moving text smoothly and ceases redaction immediately when text leaves the screen.
- **3 Redaction Styles**: Gaussian Blur, Pixelate (mosaic), or Solid Opaque Box.
- **Smart Detection**: Fuzzy matching (tolerates OCR typos), auto-detection of email addresses and phone numbers.
- **High-Speed Direct Pipe**: Streams directly into FFmpeg (`libx264`, `CRF 18`, lossless audio copy `-c:a copy`).
- **100% Private & Local**: Zero data leaves your machine.

---

## Requirements

- Python 3.10 or higher
- Windows / macOS / Linux

---

## Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/salah101101/video-text-redactor.git
cd video-text-redactor
```

### 2. Run Setup & Launch

#### Windows:
Double-click `run.bat` or run:
```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

#### macOS / Linux:
```bash
chmod +x run.sh
./run.sh
```

The application will open automatically at **http://localhost:8000**

---

## How to Use

1. **Upload Video**: Drag and drop any video file (MP4, MOV, AVI, MKV, WebM).
2. **Specify Targets**: Type the words, names, or emails you want to hide (one per line), or enable auto-email/phone switches.
3. **Quick Scan (Optional)**: Click **Scan & Preview** to see sample snapshots with marked detection boxes.
4. **Export**: Choose your redaction style and click **Process Video (MP4)**.

---

## Project Architecture

```
video-text-redactor/
├── backend/
│   ├── app.py              # FastAPI REST endpoints & background tasks
│   ├── config.py           # Directory paths & defaults
│   ├── ocr_engine.py       # EasyOCR engine & fuzzy matching
│   └── video_processor.py  # ActiveTrack & FFmpeg streaming pipeline
├── frontend/
│   ├── index.html          # Clean dark UI
│   ├── style.css           # Responsive styles
│   └── app.js              # State & polling controller
├── requirements.txt        # Pinned dependencies
├── run.bat                 # Windows runner
├── run.sh                  # macOS/Linux runner
└── run.py                  # Server entry point
```

---

## Contributing

Contributions, issues, and feature requests are welcome. Feel free to open an issue or submit a pull request.

---

## License

Distributed under the **MIT License**. See `LICENSE` for more information.
