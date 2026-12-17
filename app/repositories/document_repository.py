import os
from datetime import date
from pathlib import Path

from config import UPLOADS
from app.core.database import rows
from app.core.utils import stamp, today, valid_date
from app.services.document_service import IDENTITY_DOCUMENT_TYPES, required_documents


# --- MISSING DOCUMENTS QUERY (app.py L9158-L9202) ---
def missing_documents(user):

    valid_documents = set()

    documents = rows("""

        SELECT category, filename, expiry_date

        FROM documents

        WHERE user_id=?

        AND status IN ('Pending','Verified')

    """, (user["id"],))

    for document in documents:

        expiry = document["expiry_date"]

        filename = Path(document["filename"]).name

        if (

            expiry

            and valid_date(expiry)

            and expiry >= today()

            and (UPLOADS / filename).is_file()

        ):

            valid_documents.add(document["category"])

    return [

        category

        for category in required_documents(user)

        if category not in valid_documents

    ]


# --- IDENTITY DOCUMENTS QUERY (app.py L16562-L16699) ---
def identity_documents(uid):

    documents = rows("""

        SELECT id, category, filename,
               original_name, expiry_date,
               status, uploaded_at

        FROM documents

        WHERE user_id=?

        ORDER BY id DESC

    """, (uid,))

    results = []

    for key, label, category in IDENTITY_DOCUMENT_TYPES:

        categories = {category}

        if key == "health_insurance":

            categories.add("Health Insurance")

        document = next(

            (
                item for item in documents
                if item["category"] in categories
            ),

            None

        )

        result = {

            "key": key,

            "label": label,

            "category": category,

            "id": None,

            "expiry": "",

            "status": "Not Submitted",

            "expiry_status": "Missing",

            "expiry_color": "#111111",

            "available": False,

            "valid": False

        }

        if document:

            filename = document["filename"] or ""

            available = bool(

                filename

                and Path(filename).name == filename

                and (UPLOADS / filename).is_file()

            )

            expiry = document["expiry_date"] or ""

            result.update({

                "id": document["id"],

                "expiry": expiry,

                "status": document["status"],

                "available": available

            })

            if available and valid_date(expiry):

                remaining = (

                    date.fromisoformat(expiry)

                    - date.fromisoformat(today())

                ).days

                if remaining < 0:

                    result["expiry_status"] = "Expired"

                    result["expiry_color"] = "#111111"

                elif remaining <= 30:

                    result["expiry_status"] = "Expiring Soon"

                    result["expiry_color"] = "#555555"

                else:

                    result["expiry_status"] = "Valid"

                    result["expiry_color"] = "#333333"

                result["valid"] = (

                    remaining >= 0

                    and document["status"] in (

                        "Pending",

                        "Verified"

                    )

                )

            elif available:

                result["expiry_status"] = "Expiry Date Required"

        results.append(result)

    return results


# --- STORE IDENTITY DOCUMENTS (app.py L16904-L16965) ---
def store_identity_documents(
    connection,
    uid,
    uploads,
    created_files
):

    for document in uploads:

        destination = UPLOADS / document["filename"]

        with destination.open("xb") as file:

            created_files.append(destination)

            file.write(document["raw"])

            file.flush()

            os.fsync(file.fileno())

        connection.execute("""

            INSERT INTO documents (

                user_id,

                title,

                category,

                filename,

                original_name,

                expiry_date,

                status,

                uploaded_at

            )

            VALUES (?,?,?,?,?,?,'Pending',?)

        """, (

            uid,

            document["category"],

            document["category"],

            document["filename"],

            document["original_name"],

            document["expiry"],

            stamp()

        ))
