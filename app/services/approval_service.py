from flask import abort, g

from app.core.database import insert, row, rows
from app.core.permissions import admin
from app.core.security import audit
from app.core.utils import stamp


# --- APPROVAL DECISION LOGGER 
def decision(module, record_id, uid, status):

    insert("approval_history", {
        "module": module,
        "record_id": record_id,
        "employee_id": uid,
        "decision": status,
        "decided_by": g.user["id"],
        "created_at": stamp()
    })

    audit(f"{module} #{record_id}: {status}")


# --- WORKFLOW MODULES 
WORKFLOW_MODULES = (

    "timesheets",
    "extra-work",
    "leaves",
    "support",
    "tickets"

)


# --- APPROVAL WORKFLOW ENGINE 
def approval_chain(uid, module):

    route = row("""

        SELECT lead_id, manager_id

        FROM approval_routes

        WHERE user_id=?

        AND module=?

    """, (

        uid,

        module

    ))

    if not route:

        return []

    return [

        reviewer

        for reviewer in (

            route["lead_id"],

            route["manager_id"]

        )

        if reviewer

    ]


def next_reviewer(uid, module, record_id):

    approved_reviewers = {

        item["reviewer_id"]

        for item in rows("""

            SELECT reviewer_id

            FROM delegated_approvals

            WHERE module=?

            AND record_id=?

        """, (

            module,

            record_id

        ))

    }

    for reviewer in approval_chain(uid, module):

        if reviewer not in approved_reviewers:

            return reviewer

    return None


def is_reviewer():

    if not g.user:

        return False

    if admin():

        return True

    return bool(row("""

        SELECT user_id

        FROM approval_routes

        WHERE lead_id=?

        OR manager_id=?

        LIMIT 1

    """, (

        g.user["id"],

        g.user["id"]

    )))


def approval_stage(uid, module, record_id):

    reviewer_id = next_reviewer(

        uid,

        module,

        record_id

    )

    if not reviewer_id:

        return "Awaiting HR approval"

    reviewer = row("""

        SELECT name,status

        FROM users

        WHERE id=?

    """, (reviewer_id,))

    if not reviewer or reviewer["status"] != "Approved":

        return "Waiting for HR to reassign reviewer"

    return "Awaiting " + reviewer["name"]


def routed_record(module, record_id):

    if module not in WORKFLOW_MODULES:

        abort(404)

    table = MODULES[module]["table"]

    sql = f"SELECT * FROM {table} WHERE id=?"

    arguments = [record_id]

    if table == "employee_records":

        sql += " AND module=?"

        arguments.append(module)

    record = row(sql, arguments)

    if not record:

        abort(404)

    return record


# --- HR FINAL APPROVAL CHECK 
def workflow_hr_final(uid, module):

    configuration = row("""

        SELECT hr_final

        FROM approval_routes

        WHERE user_id=?

        AND module=?

    """, (

        uid,

        module

    ))

    return bool(

        configuration and configuration["hr_final"]

    )


# --- SL APPROVAL MODULES 
SL_APPROVAL_MODULES = (

    "timesheets",

    "extra-work",

    "leaves",

    "support",

    "tickets"

)
