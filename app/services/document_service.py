import io
import os
import uuid
from pathlib import Path

from flask import abort, flash, request
from PIL import Image
from werkzeug.utils import secure_filename

from config import UPLOADS
from app.core.database import db, insert
from app.core.modules import DOCUMENT_TYPES
from app.core.security import audit
from app.core.utils import stamp, today, valid_date


# --- DEFAULT REQUIRED DOCUMENTS (app.py L8813-L8819) ---
DEFAULT_REQUIRED_DOCUMENTS = (

    "Passport",
    "Emirates ID",
    "Residence Visa"

)


# --- REQUIRED DOCUMENT CONFIGURATION (app.py L9141-L9155) ---
def required_documents(user):

    if user["required_docs"] is None:

        return DEFAULT_REQUIRED_DOCUMENTS

    return tuple(

        document

        for document in user["required_docs"].split("|")

        if document in DOCUMENT_TYPES

    )


# --- ONBOARDING DOCUMENT UPLOAD (app.py L9415-L9542) ---
def save_onboarding_document(uid, category, expiry):

    uploaded = request.files.get("document")

    if not uploaded or not uploaded.filename:

        abort(400)

    if not valid_date(expiry) or expiry < today():

        flash(
            "A valid, unexpired expiry date is required.",
            "error"
        )

        return False

    original = secure_filename(uploaded.filename)

    extension = Path(original).suffix.lower()

    if extension not in (

        ".pdf",

        ".jpg",

        ".jpeg",

        ".png"

    ):

        abort(400)

    raw = uploaded.read(
        8 * 1024 * 1024 + 1
    )

    if not raw:

        abort(400)

    if len(raw) > 8 * 1024 * 1024:

        abort(413)

    if extension == ".pdf":

        if not raw.startswith(b"%PDF-"):

            abort(400)

    else:

        try:

            with Image.open(io.BytesIO(raw)) as image:

                if image.format not in ("JPEG", "PNG"):

                    abort(400)

                if image.width * image.height > 20_000_000:

                    abort(400)

                image.verify()

        except (

            OSError,

            ValueError,

            Image.DecompressionBombError

        ):

            abort(400)

    filename = uuid.uuid4().hex + extension

    destination = UPLOADS / filename

    try:

        with destination.open("xb") as document:

            document.write(raw)

            document.flush()

            os.fsync(document.fileno())

        insert("documents", {

            "user_id": uid,

            "title": category,

            "category": category,

            "filename": filename,

            "original_name": original,

            "expiry_date": expiry,

            "status": "Pending",

            "uploaded_at": stamp()

        })

    except Exception:

        db().rollback()

        destination.unlink(missing_ok=True)

        raise

    audit(
        "Submitted onboarding document: " + category
    )

    return True


# --- MANDATORY IDENTITY DOCUMENT TYPES (app.py L16493-L16503) ---
IDENTITY_DOCUMENT_TYPES = (

    ("emirates_id", "Emirates ID", "Emirates ID"),

    ("passport", "Passport Copy", "Passport"),

    ("health_insurance", "Health Insurance", "Medical Insurance"),

    ("uae_visa", "UAE Residence Visa Copy", "Residence Visa"),

)


# --- IDENTITY DOCUMENT VALIDATION (app.py L16735-L16813) ---
def prepare_identity_document(uploaded):

    original = secure_filename(uploaded.filename or "")

    extension = Path(original).suffix.lower()

    if extension not in (".pdf", ".jpg", ".jpeg", ".png"):

        raise ValueError(
            "Only PDF, JPG and PNG documents are allowed."
        )

    raw = uploaded.read(3 * 1024 * 1024 + 1)

    if not raw:

        raise ValueError("The document is empty.")

    if len(raw) > 3 * 1024 * 1024:

        raise ValueError(
            "Each document must be smaller than 3 MB."
        )

    if extension == ".pdf":

        if not raw.startswith(b"%PDF-"):

            raise ValueError("Invalid PDF document.")

    else:

        try:

            with Image.open(io.BytesIO(raw)) as image:

                expected = (

                    "PNG" if extension == ".png"

                    else "JPEG"

                )

                if image.format != expected:

                    raise ValueError(
                        "Image contents do not match its extension."
                    )

                if image.width * image.height > 20_000_000:

                    raise ValueError(
                        "Document image is too large."
                    )

                image.verify()

        except (

            OSError,

            Image.DecompressionBombError

        ) as error:

            raise ValueError(
                "Invalid document image."
            ) from error

    return {

        "raw": raw,

        "original_name": original,

        "filename": uuid.uuid4().hex + extension

    }
