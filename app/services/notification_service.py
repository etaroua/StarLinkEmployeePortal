import re as nc2_re
import re as nt3_re

from flask import g, url_for

from app import app
from app.core.database import db, row, rows
from app.core.modules import MODULES
from app.core.permissions import admin
from app.core.utils import sl_uae_notification_time
from app.services.approval_service import SL_APPROVAL_MODULES


# --- NOTIFICATION CENTRE V2 HELPERS (app.py L57134-L57172) ---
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


# --- CLICKABLE NOTIFICATIONS V3 HELPERS (app.py L58132-L58136, L58253-L58551) ---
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


# --- PORTAL NOTIFICATION DB HELPERS & PENDING APPROVALS (app.py L22896-L22919, L22926-L22946, L23506-L23699) ---
SL_FIX_ROUTED = tuple(
    globals().get(
        "SL_APPROVAL_MODULES",
        globals().get(
            "WORKFLOW_MODULES",
            globals().get("ROUTED", ())
        )
    )
)

SL_FIX_SHAREABLE = (
    "tickets",
    "support",
    "leaves",
    "timesheets",
    "extra-work",
    "tasks",
    "onboarding",
    "assets",
    "trainings",
    "skills",
    "transportation",
    "team-calendar"
)


def sl_fix_table_exists(connection, table):

    return bool(connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type='table'
        AND name=?
        """,
        (table,)
    ).fetchone())


def sl_fix_columns(connection, table):

    return {
        item[1]
        for item in connection.execute(
            f"PRAGMA table_info({table})"
        )
    }


def sl_fix_pending_approvals():

    if not g.user:
        return []

    uid = g.user["id"]

    connection = db()

    results = []

    for module, config in MODULES.items():

        if module in ("attendance", "hr-notes"):
            continue

        routed = module in SL_FIX_ROUTED

        if not admin() and not routed:
            continue

        table = config.get("table")

        if not table:
            continue

        if not sl_fix_table_exists(connection, table):
            continue

        columns = sl_fix_columns(
            connection,
            table
        )

        if not {
            "id", "user_id", "status"
        }.issubset(columns):

            continue

        sql = f"""

            SELECT

                r.id,
                r.user_id,
                r.status,
                u.name AS employee_name,

                COALESCE((

                    SELECT MAX(h.id)
                    FROM approval_history h

                    WHERE h.module=?
                    AND h.record_id=r.id

                ),0) AS history_version,

                COALESCE((

                    SELECT MAX(n.id)
                    FROM sl_notifications n

                    WHERE n.module=?
                    AND n.record_id=r.id

                ),0) AS record_version

            FROM {table} r

            JOIN users u ON u.id=r.user_id

            WHERE r.status IN (
                'Pending',
                'Open',
                'In Progress'
            )

        """

        args = [module, module]

        if table == "employee_records":

            sql += " AND r.module=?"

            args.append(module)

        for item in rows(sql, args):
            if item["user_id"] == uid:
                continue


            reviewer = None

            if routed:

                helper = globals().get(
                    "next_reviewer"
                )

                if helper:

                    reviewer = helper(

                        item["user_id"],
                        module,
                        item["id"]

                    )

            if admin():

                # HR receives requests at the HR stage.

                if reviewer is not None:
                    continue

            else:

                if reviewer != uid:
                    continue

                if item["user_id"] == uid:
                    continue

            key = (

                f"{module}:{item['id']}:"

                f"{item['history_version']}:"

                f"{item['record_version']}:"

                f"{item['status']}"

            )

            if admin() and "review_record" in app.view_functions:

                destination = url_for(

                    "review_record",

                    module=module,

                    record_id=item["id"]

                )

            elif "team_approvals" in app.view_functions:

                destination = url_for("team_approvals")

            else:

                destination = url_for("dashboard")

            results.append({

                "key": key,

                "employee": item["employee_name"],

                "title": config.get("title", module),

                "record_id": item["id"],

                "url": destination

            })

    seen = {

        item["notification_key"]

        for item in rows("""

            SELECT notification_key

            FROM sl_approval_notification_reads

            WHERE user_id=?

        """, (uid,))

    }

    for item in results:

        item["read"] = item["key"] in seen

    return results
