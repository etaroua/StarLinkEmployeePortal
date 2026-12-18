import os
import secrets
import base64

from pathlib import Path
from datetime import timezone, timedelta

BASE = Path(__file__).resolve().parent
# DATA_DIR can point to a mounted Render persistent disk.
DATA_DIR = Path(os.getenv("DATA_DIR") or str(BASE)).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE = DATA_DIR / "sscm.db"
UPLOADS = DATA_DIR / "private_uploads"
LOGO_FILE = BASE / "star_link_logo.png"
WEBSITE_LOGO_FILE = BASE / "starlink-logo.png"
SECRET_FILE = DATA_DIR / ".secret_key"

UPLOADS.mkdir(parents=True, exist_ok=True)

SECRET = os.getenv("SECRET_KEY")

if not SECRET:
    if os.getenv("RENDER") == "true":
        raise RuntimeError(
            "Set SECRET_KEY in Render Environment before deployment."
        )

    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(
            secrets.token_hex(32),
            encoding="utf-8"
        )

    SECRET = SECRET_FILE.read_text(
        encoding="utf-8"
    ).strip()

ADMIN_EMAIL = os.getenv(
    "SSCM_ADMIN_EMAIL",
    "admin@company.com"
).lower()

LOGO = ""

if LOGO_FILE.exists():
    LOGO = (
        "data:image/png;base64,"
        + base64.b64encode(
            LOGO_FILE.read_bytes()
        ).decode()
    )

WEBSITE_LOGO = ""

if WEBSITE_LOGO_FILE.exists():
    WEBSITE_LOGO = (
        "data:image/png;base64,"
        + base64.b64encode(
            WEBSITE_LOGO_FILE.read_bytes()
        ).decode()
    )

ALLOWED_FILES = {
    "pdf", "png", "jpg", "jpeg", "docx", "xlsx"
}

SL_UAE_TIMEZONE = timezone(
    timedelta(hours=4),
    name="GST"
)
