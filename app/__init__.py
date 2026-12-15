import os

from datetime import timedelta
from flask import Flask

from config import SECRET

app = Flask(__name__)

app.config.update(
    SECRET_KEY=SECRET,
    MAX_CONTENT_LENGTH=16 * 1024 * 1024,
    MAX_FORM_MEMORY_SIZE=2_100_000,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1" or os.getenv("RENDER") == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8)
)
