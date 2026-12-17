from pathlib import Path

from flask import abort, g, send_from_directory
from werkzeug.utils import secure_filename

from config import UPLOADS
from app import app
from app.core.database import row
from app.core.decorators import login_required
from app.core.permissions import admin
from app.core.security import audit
from app.models.employee_record import owned_record


# --- DOCUMENT DOWNLOAD 
@app.route("/document/<int:record_id>/download")
@login_required
def download_document(record_id):

    item = owned_record("documents", record_id)

    audit(f"Downloaded document #{record_id}")

    return send_from_directory(
        str(UPLOADS),
        item["filename"],
        as_attachment=True,
        download_name=item["original_name"]
    )


# --- SECURE IDENTITY DOCUMENT DOWNLOAD (app.py L16984-L17052) ---
@app.get("/profile-document/<int:record_id>")
@login_required
def identity_document_copy(record_id):

    document = row("""

        SELECT *

        FROM documents

        WHERE id=?

        AND category IN (

            'Emirates ID',

            'Passport',

            'Medical Insurance',

            'Health Insurance', 'Residence Visa'

        )

    """, (record_id,))

    if not document:

        abort(404)

    if not admin() and document["user_id"] != g.user["id"]:

        abort(404)

    filename = document["filename"] or ""

    if not filename or Path(filename).name != filename:

        abort(404)

    if not (UPLOADS / filename).is_file():

        abort(404)

    audit(
        f"Accessed personal document #{record_id}"
    )

    response = send_from_directory(

        str(UPLOADS),

        filename,

        as_attachment=True,

        download_name=secure_filename(
            document["original_name"]
        ),

        mimetype="application/octet-stream"

    )

    response.headers["Cache-Control"] = "private, no-store"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response
