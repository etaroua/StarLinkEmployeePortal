import re as nc2_re
import re as nt3_re

from flask import g

from app.core.database import row
from app.core.utils import sl_uae_notification_time


# --- NOTIFICATION CENTRE V2 HELPERS 
def nc2_time(item):

    value = str(sl_uae_notification_time(item))

    return nc2_re.sub(
        r"(\d{1,2}:\d{2}):\d{2}(?:\.\d+)?",
        r"\1",
        value
    )


def nc2_data():

    uid = g.user["id"]

    approvals = sl_fix_pending_approvals()

    count = row("""
        SELECT COUNT(*) AS total
        FROM sl_notifications
        WHERE user_id=?
        AND read_at IS NULL
    """, (uid,))

    unread = int(count["total"]) + sum(
        not item["read"] for item in approvals
    )

    return unread, approvals


def nc2_event_title(item):

    return MODULES.get(
        item["module"], {}
    ).get(
        "title",
        item["module"].replace("-", " ").title()
    )


# --- CLICKABLE NOTIFICATIONS V3 HELPERS 
def nt3_current_actor():

    user = g.get("user")

    return user["id"] if user else None


def nt3_time(item):

    value = str(
        sl_uae_notification_time(item)
    )

    return nt3_re.sub(
        r"(\d{1,2}:\d{2}):\d{2}(?:\.\d+)?",
        r"\1",
        value
    )


def nt3_document_title(item):

    data = dict(item)

    if data.get("module") != "documents":
        return ""

    if data.get("nt3_document_title"):
        return data["nt3_document_title"]

    # Recover the document title for older notifications
    # when the original document is still available.

    document = row("""

        SELECT title,category

        FROM documents

        WHERE id=?

        AND user_id=?

    """, (

        data.get("record_id"),

        g.user["id"]

    ))

    if document:

        return (
            document["title"]
            or document["category"]
            or "Document"
        )

    return "Document #" + str(
        data.get("record_id") or "Unknown"
    )


def nt3_event_title(item):

    data = dict(item)

    module = data.get("module") or "notification"

    label = MODULES.get(
        module, {}
    ).get(
        "title",
        module.replace("-", " ").title()
    )

    if module == "documents":

        if data.get("kind") == "created":
            return "New Document Uploaded"

        if data.get("kind") == "updated":
            return "Document Updated"

    if data.get("kind") == "addressed":
        return label + " — Addressed to You"

    if data.get("kind") == "approval":
        return label + " — Approval Update"

    return label


def nt3_description(item):

    data = dict(item)

    sender = data.get("nt3_sender_name")

    if data.get("module") == "documents":

        title = nt3_document_title(data)

        if data.get("kind") == "created":

            return (

                title

                + " | Uploaded by: "

                + (
                    sender
                    or "Uploader not recorded"
                )

            )

        return (

            title

            + " | "

            + str(data.get("message") or "")

            + (
                " | Updated by: " + sender
                if sender else ""
            )

        )

    message = str(
        data.get("message") or "New notification."
    )

    if sender:

        message += " | From: " + sender

    return message


def nt3_event(item):

    data = dict(item)

    sender = data.get("nt3_sender_name")

    return {

        "id": str(data["id"]),

        "type": "event",

        "sender": sender or (

            "Uploader not recorded"

            if data.get("module") == "documents"

            and data.get("kind") == "created"

            else "STAR LINK"

        ),

        "title": nt3_event_title(data),

        "message": nt3_description(data),

        "time": nt3_time(data),

        "read": bool(data.get("read_at"))

    }


def nt3_approval(item):

    title = item["title"] + " — Approval Required"

    message = (
        "Employee: " + item["employee"]
        + " | Your approval is required."
    )

    module = item["key"].split(":", 1)[0]

    sender = item["employee"]

    if module == "documents":

        document = row("""

            SELECT title,category

            FROM documents

            WHERE id=?

        """, (item["record_id"],))

        if document:

            message = (

                (document["title"] or "Document")

                + " | Your approval is required."

            )

        creator = row("""

            SELECT nt3_sender_name

            FROM sl_notifications

            WHERE module='documents'

            AND record_id=?

            AND kind='created'

            AND nt3_sender_name IS NOT NULL

            ORDER BY id

            LIMIT 1

        """, (item["record_id"],))

        sender = (

            creator["nt3_sender_name"]

            if creator

            else "Employee: " + item["employee"]

        )

    return {

        "id": item["key"],

        "type": "approval",

        "sender": sender,

        "title": title,

        "message": message,

        "time": "Awaiting your decision",

        "read": bool(item["read"])

    }
