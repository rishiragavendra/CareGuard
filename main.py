"""Entry point on Vercel: the same app as backend/app/main.py."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "backend"))
os.environ.setdefault("CAREGUARD_FRONTEND", os.path.join(HERE, "frontend"))

from app.main import app  # noqa: E402,F401
