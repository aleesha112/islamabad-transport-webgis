# Entry file for Vercel. It loads the Flask app that lives in backend/app.py
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app import app  # noqa: E402,F401
