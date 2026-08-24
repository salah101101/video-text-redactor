import sys
import os
import webbrowser
import threading
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
if os.path.exists('venv'):
    venv_site = os.path.join('venv', 'Lib', 'site-packages')
    if os.path.exists(venv_site):
        sys.path.insert(0, os.path.abspath(venv_site))

print("=" * 60)
print(" Video Text Redactor")
print(" Redact sensitive text from videos — locally & privately")
print("=" * 60)

url = "http://localhost:8000"
print(f"\n Opening browser at: {url}")
threading.Timer(2.0, lambda: webbrowser.open(url)).start()

import uvicorn
uvicorn.run("backend.app:app", host="127.0.0.1", port=8000, reload=False)
