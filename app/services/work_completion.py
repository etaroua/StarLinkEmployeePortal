"""Work completion V2 (app.py L29140-L29970).

Provides the helpers and route used by the completed-work tracking
section of module pages. Keeps the exact logic from the original
monolith: timestamps, load, can_change and notification.
"""
import hmac as sl_wc_hmac
from datetime import (
    datetime as _wc_datetime,
    timedelta as _wc_timedelta,
    timezone as _wc_timezone,
)

from flask import g

from app.core.database import rows
from app.core.database_init import sl_wc_enabled
from app.core.permissions import admin, allowed

SL_WC_TZ = _wc_timezone(_wc_timedelta(hours=4))


# --- REAL UAE DATE AND TIME (app.py L29155-L29167) ---
def sl_wc_stamp():
    return _wc_datetime.now(SL_WC_TZ).isoformat(timespec="seconds")


def sl_wc_format(value):

    if not value:
        return "Not recorded"

    try:
        dt = _wc_datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if dt.tzinfo is None:
            dt = dt.replace(
                tzinfo=SL_WC_TZ
            )

        return dt.astimezone(
            SL_WC_TZ
        ).strftime(
            "%d %b %Y, %I:%M:%S %p"
        )

    except (ValueError, TypeError):
        return str(value)


# --- ORIGINAL CREATION TIMESTAMP (app.py L29169-L29200) ---
def sl_wc_created(module, item):

    data = dict(item)

    if module == "attendance":

        if (
            data.get("attendance_date")
            and data.get("check_in")
        ):
            return sl_wc_format(
                str(data["attendance_date"])
                + " "
                + str(data["check_in"])
            )

        return "Not recorded"

    return sl_wc_format(
        data.get("created_at")
        or data.get("uploaded_at")
    )


# --- LOAD COMPLETED RECORDS (app.py L29389-L29445) ---
def sl_wc_load(module, records):

    if not sl_wc_enabled(module):
        return {}

    if not g.user or not allowed(module, "view"):
        return {}

    ids = [
        item["id"]
        for item in records
    ]

    result = {}

    for start in range(0, len(ids), 400):

        batch = ids[start:start + 400]

        marks = ",".join(
            "?" for item in batch
        )

        query = f"""

            SELECT

                c.*,

                u.name AS closed_by_name

            FROM sl_work_completion c

            LEFT JOIN users u

            ON u.id=c.closed_by

            WHERE c.module=?

            AND c.record_id IN ({marks})

        """

        for item in rows(
            query,
            [module] + batch
        ):

            result[item["record_id"]] = dict(item)

    return result


# --- EMPLOYEE, MANAGER AND ADMIN PERMISSIONS (app.py L29446-L29581) ---
def sl_wc_can_change(module, item):

    if not g.user:
        return False

    if not sl_wc_enabled(module):
        return False

    if not allowed(module, "view"):
        return False

    # Administrators can manage all work records.
    if admin():
        return True

    # Employees can manage their own authorized requests.
    if item["user_id"] == g.user["id"]:

        return (

            allowed(module, "edit")

            or (

                module in (

                    "tickets",

                    "support",

                    "tasks",

                    "leaves",

                    "timesheets",

                    "extra-work"

                )

                and allowed(module, "create")

            )

        )

    # Managers must have assigned team access.
    manage = globals().get(
        "sl_can_manage_employee"
    )

    return bool(

        manage

        and manage(item["user_id"])

        and allowed(module, "edit")

    )


# --- NOTIFY EMPLOYEES AND SELECTED RECIPIENTS (app.py L29584-L29659) ---
def sl_wc_notify(
    c,
    module,
    record_id,
    owner,
    action,
    timestamp
):

    def columns(table):

        return {

            item[1]

            for item in c.execute(

                "PRAGMA table_info(" + table + ")"

            )

        }

    required_columns = {

        "user_id",

        "module",

        "record_id",

        "kind",

        "message",

        "created_at"

    }

    if not required_columns <= columns(

        "sl_notifications"

    ):

        return

    ids = {owner}

    recipient_tables = [

        (

            "sl_request_recipients",

            "recipient_id"

        ),

        (

            "sl_request_approvers",

            "reviewer_id"

        )

    ]

    for table, field in recipient_tables:

        if {

            field,

            "module",

            "record_id"

        } <= columns(table):

            query = f"""

                SELECT {field}

                FROM {table}

                WHERE module=?

                AND record_id=?

            """

            ids.update(

                item[0]

                for item in c.execute(

                    query,

                    (module, record_id)

                )

            )

    for uid in ids - {g.user["id"], None}:

        description = (

            "completed"

            if action == "close"

            else "reopened"

        )

        message = (

            f"Work record #{record_id} "

            f"has been {description}."

        )

        c.execute("""

            INSERT INTO sl_notifications (

                user_id,

                module,

                record_id,

                kind,

                message,

                created_at

            )

            SELECT id,?,?,?,?,?

            FROM users

            WHERE id=?

            AND status='Approved'

        """, (

            module,

            record_id,

            "work_" + action,

            message,

            timestamp,

            uid

        ))


# --- REGISTER WEBSITE FUNCTIONS (app.py L29930-L29940) ---
SL_WC_GLOBALS = {

    "sl_wc_enabled": sl_wc_enabled,

    "sl_wc_format": sl_wc_format,

    "sl_wc_created": sl_wc_created,

    "sl_wc_load": sl_wc_load,

    "sl_wc_can_change": sl_wc_can_change,

}
