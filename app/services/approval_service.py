from flask import abort, g, request

from app.core.database import db, insert, row, rows
from app.core.modules import MODULES
from app.core.permissions import admin, require
from app.core.security import audit
from app.core.utils import stamp


# --- APPROVAL DECISION LOGGER (app.py L777-L788) ---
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


# --- WORKFLOW MODULES (app.py L8803-L8811) ---
WORKFLOW_MODULES = (

    "timesheets",
    "extra-work",
    "leaves",
    "support",
    "tickets"

)


# --- APPROVAL WORKFLOW ENGINE (app.py L9912-L10076) ---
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


# --- HR FINAL APPROVAL CHECK (app.py L20189-L20213) ---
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


# --- SL APPROVAL MODULES (app.py L20299-L20311) ---
SL_APPROVAL_MODULES = (

    "timesheets",

    "extra-work",

    "leaves",

    "support",

    "tickets"

)


# --- REQUEST INSERTION & ELIGIBLE APPROVER CHAIN (app.py L20496-L20595, L38759-L38845, L20603-L20800, L25035-L25265, L26149-L26444, L38885-L38905) ---
def sl_eligible_people(uid, module):

    return rows("""

        SELECT u.id, u.name,
               u.designation, u.department

        FROM users u

        WHERE u.status='Approved'

        AND u.role='Employee'

        AND u.id!=?

        AND (

            EXISTS (

                SELECT 1

                FROM sl_eligible_approvers a

                WHERE a.user_id=?

                AND a.module=?

                AND a.reviewer_id=u.id

            )

            OR EXISTS (

                SELECT 1

                FROM approval_routes r

                WHERE r.user_id=?

                AND r.module=?

                AND (

                    r.lead_id=u.id

                    OR r.manager_id=u.id

                )

            )

        )

        ORDER BY u.name

    """, (

        uid,

        uid,

        module,

        uid,

        module

    ))


def sl_form_approvers(module):

    if not g.user:
        return []

    if module not in SL_APPROVAL_MODULES:
        return []

    if admin():

        # HR can select any active employee as a reviewer.

        return rows("""

            SELECT id,name,designation,department

            FROM users

            WHERE status='Approved'

            AND role='Employee'

            ORDER BY name

        """)

    return sl_eligible_people(
        g.user["id"],
        module
    )


def sl_default_chain(uid, module):

    if module not in SL_APPROVAL_MODULES:
        return []

    route = row("""
        SELECT lead_id, manager_id
        FROM approval_routes
        WHERE user_id=?
        AND module=?
    """, (uid, module))

    # No configuration is required to submit a record.

    if not route:
        return []

    reviewers = []

    for reviewer_id in (
        route["lead_id"],
        route["manager_id"]
    ):

        if not reviewer_id:
            continue

        if reviewer_id == uid:
            continue

        if reviewer_id in reviewers:
            continue

        person = row("""
            SELECT id
            FROM users
            WHERE id=?
            AND status='Approved'
            AND role='Employee'
        """, (reviewer_id,))

        # Missing or inactive reviewers must not
        # prevent an employee from submitting work.

        if person:
            reviewers.append(reviewer_id)

    return reviewers


def sl_required_reviewers(uid, module):

    if module not in SL_APPROVAL_MODULES:
        return []

    employee = row("""
        SELECT id, role, status
        FROM users
        WHERE id=?
    """, (uid,))

    if not employee:
        abort(404)

    if employee["status"] != "Approved":
        abort(403)

    if employee["role"] == "Admin":
        return []

    optional_helper = globals().get(
        "sl_optional_stages"
    )

    if callable(optional_helper):

        if optional_helper(uid):
            return []

    # Existing valid reviewers are retained.
    # Employees without reviewers can still submit.

    return sl_default_chain(uid, module)


def sl_insert_request(module, table, data):

    if module not in SL_APPROVAL_MODULES:

        return insert(table, data)

    uid = data["user_id"]

    submitted = [

        value

        for value in request.form.getlist("sl_reviewer")

        if value

    ]

    if len(submitted) > 10:

        abort(400)

    try:

        selected = [

            int(value)

            for value in submitted

        ]

    except (TypeError, ValueError):

        abort(400)

    if len(selected) != len(set(selected)):

        abort(400)

    if uid in selected:

        abort(400)

    connection = db()

    try:

        connection.execute("BEGIN IMMEDIATE")

        if admin():

            allowed_ids = {

                item["id"]

                for item in sl_form_approvers(module)

                if item["id"] != uid

            }

        else:

            if uid != g.user["id"]:

                abort(403)

            allowed_ids = {

                item["id"]

                for item in sl_eligible_people(uid, module)

            }

            # Employees must choose at least one reviewer
            # whenever authorized choices exist.

            # Use the configured approval route when no additional reviewer is selected.
            pass

        # Prevent forged or unauthorized reviewer selection.

        if any(
            reviewer not in allowed_ids
            for reviewer in selected
        ):

            abort(403)

        # Use the existing route when no choices were made.

        if not selected:

            selected = sl_default_chain(uid, module)

        # Required reviewers cannot be removed by employees.

        mandatory_reviewers = sl_required_reviewers(
            uid,
            module
        )

        # Mandatory Team Lead and Reporting Manager
        # always appear first, followed by additional
        # approvers selected by the employee.

        selected = list(dict.fromkeys(

            mandatory_reviewers + selected

        ))

        # Reject inactive or unauthorized reviewers.

        if any(
            reviewer not in allowed_ids
            for reviewer in selected
        ):

            abort(
                403,
                description="An assigned reviewer is unavailable."
            )

        if len(selected) > 10:

            abort(
                400,
                description="A maximum of 10 approvers is allowed."
            )

        # Every new request begins in its initial state.

        data = dict(data)

        data["status"] = MODULES[module]["initial"]

        keys = list(data)

        placeholders = ",".join(
            "?" for key in keys
        )

        cursor = connection.execute(

            f"INSERT INTO {table} "

            f"({','.join(keys)}) "

            f"VALUES ({placeholders})",

            [data[key] for key in keys]

        )

        record_id = cursor.lastrowid

        for position, reviewer in enumerate(
            selected,
            start=1
        ):

            connection.execute("""

                INSERT INTO sl_request_approvers

                (
                    module,
                    record_id,
                    reviewer_id,
                    position
                )

                VALUES (?,?,?,?)

            """, (

                module,

                record_id,

                reviewer,

                position

            ))

        connection.commit()

        return record_id

    except Exception:

        connection.rollback()

        raise


_sl_repair_previous_insert = sl_insert_request


def sl_insert_request(module, table, data):

    routed_modules = globals().get(
        "SL_APPROVAL_MODULES",
        globals().get("ROUTED", ())
    )

    if module not in routed_modules:

        return _sl_repair_previous_insert(
            module,
            table,
            data
        )

    uid = data["user_id"]

    employee = row("""

        SELECT id,name,role,status

        FROM users

        WHERE id=?

    """, (uid,))

    if not employee:

        abort(
            400,
            description="Please select a valid employee."
        )

    if employee["status"] != "Approved":

        abort(
            400,
            description="The employee account is not active."
        )

    if not admin() and uid != g.user["id"]:

        abort(403)


    # =====================================================
    # READ SELECTED APPROVERS
    # =====================================================

    submitted = [

        value

        for value in request.form.getlist("sl_reviewer")

        if value.strip()

    ]

    try:

        selected = [
            int(value)
            for value in submitted
        ]

    except (ValueError, TypeError):

        abort(
            400,
            description="Please select valid approvers."
        )

    if len(selected) > 10:

        abort(
            400,
            description="Select a maximum of 10 approvers."
        )

    if len(selected) != len(set(selected)):

        abort(
            400,
            description="The same approver cannot be selected twice."
        )

    if uid in selected:

        abort(
            400,
            description="Employees cannot approve their own requests."
        )


    # =====================================================
    # VALIDATE AUTHORIZED REVIEWERS
    # =====================================================

    if admin():

        candidates = sl_form_approvers(module)

    else:

        candidates = sl_eligible_people(
            uid,
            module
        )

    allowed_ids = {

        person["id"]

        for person in candidates

        if person["id"] != uid

    }

    if any(
        reviewer not in allowed_ids
        for reviewer in selected
    ):

        abort(
            403,
            description="An unauthorized approver was selected."
        )


    # =====================================================
    # CHECK MANDATORY APPROVAL STAGES
    # =====================================================

    mandatory = []

    required_helper = globals().get(
        "sl_required_reviewers"
    )

    if required_helper:

        mandatory = required_helper(
            uid,
            module
        )

    default_helper = globals().get(
        "sl_default_chain"
    )

    defaults = (

        default_helper(uid, module)

        if default_helper

        else []

    )

    final_reviewers = list(dict.fromkeys(

        mandatory + (selected or defaults)

    ))

    if len(final_reviewers) > 10:

        abort(

            400,

            description=(
                "The request exceeds the maximum "
                "of 10 approval stages."
            )

        )

    if uid in final_reviewers:

        abort(

            400,

            description=(
                "Your approval configuration contains "
                "a self-approval assignment. Contact HR."
            )

        )

    if any(

        reviewer not in allowed_ids

        for reviewer in final_reviewers

    ):

        abort(

            400,

            description=(
                "A configured reviewer is inactive or "
                "unavailable. HR must update the approval route."
            )

        )


    # =====================================================
    # PRESERVE ORIGINAL APPROVAL AND NOTIFICATION SYSTEM
    # =====================================================

    return _sl_repair_previous_insert(

        module,

        table,

        data

    )


_sl_team_previous_insert = sl_insert_request


def sl_insert_request(module, table, data):

    if module not in SL_APPROVAL_MODULES:

        return _sl_team_previous_insert(
            module,
            table,
            data
        )

    if table != MODULES[module]["table"]:

        abort(400)

    uid = data["user_id"]

    if not admin() and uid != g.user["id"]:

        abort(403)

    try:

        selected = list(dict.fromkeys(

            int(value)

            for value in request.form.getlist(
                "sl_reviewer"
            )

            if value.strip()

        ))

    except (TypeError, ValueError):

        abort(
            400,
            description="Select valid approvers."
        )

    if uid in selected or g.user["id"] in selected:

        abort(
            400,
            description="Self-approval is not permitted."
        )

    if len(selected) > 50:

        abort(
            400,
            description="Maximum 50 reviewers allowed."
        )

    connection = db()

    try:

        connection.execute("BEGIN IMMEDIATE")

        # Retain mandatory HR-configured stages.

        required_helper = globals().get(
            "sl_required_reviewers"
        )

        required = (

            required_helper(uid, module)

            if required_helper

            else []

        )

        defaults = sl_default_chain(
            uid,
            module
        )

        # Mandatory reviewers come first.
        # Additional reviewers follow.

        reviewers = list(dict.fromkeys(

            required + (selected or defaults)

        ))

        if len(reviewers) > 50:

            abort(
                400,
                description=(
                    "The complete approval route "
                    "cannot exceed 50 reviewers."
                )
            )

        for reviewer_id in reviewers:

            if reviewer_id == uid:

                abort(
                    400,
                    description="Self-approval is not allowed."
                )

            reviewer = connection.execute("""

                SELECT id

                FROM users

                WHERE id=?

                AND role='Employee'

                AND status='Approved'

            """, (reviewer_id,)).fetchone()

            if not reviewer:

                abort(

                    400,

                    description=(
                        "A selected reviewer is unavailable."
                    )

                )

        require_hr = bool(

            workflow_hr_final(uid, module)

            or request.form.get(
                "sl_request_hr"
            ) == "1"

            or not reviewers

        )

        data = dict(data)

        data["status"] = MODULES[module]["initial"]

        keys = list(data)

        placeholders = ",".join(
            "?" for key in keys
        )

        cursor = connection.execute(

            f"INSERT INTO {table} "

            f"({','.join(keys)}) "

            f"VALUES ({placeholders})",

            [data[key] for key in keys]

        )

        record_id = cursor.lastrowid

        connection.execute("""

            INSERT INTO sl_request_options

            (module,record_id,require_hr)

            VALUES (?,?,?)

        """, (

            module,

            record_id,

            int(require_hr)

        ))

        for position, reviewer_id in enumerate(
            reviewers,
            start=1
        ):

            connection.execute("""

                INSERT INTO sl_request_approvers

                (
                    module,
                    record_id,
                    reviewer_id,
                    position
                )

                VALUES (?,?,?,?)

            """, (

                module,

                record_id,

                reviewer_id,

                position

            ))

        # Preserve existing Address To recipients.

        recipient_helper = globals().get(
            "sl_store_request_recipients"
        )

        if recipient_helper:

            recipient_helper(
                connection,
                module,
                record_id
            )

        # Notify every selected reviewer when the
        # request is submitted.

        notification_table = connection.execute("""

            SELECT name

            FROM sqlite_master

            WHERE type='table'

            AND name='sl_notifications'

        """).fetchone()

        if notification_table:

            for reviewer_id in reviewers:

                connection.execute("""

                    INSERT INTO sl_notifications

                    (
                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at
                    )

                    VALUES (?,?,?,?,?,?)

                """, (

                    reviewer_id,

                    module,

                    record_id,

                    "approval_assigned",

                    "You have been included in a new approval request.",

                    stamp()

                ))

        connection.commit()

        return record_id

    except Exception:

        connection.rollback()

        raise


_sl_free_previous_insert = sl_insert_request


def sl_insert_request(module, table, data):

    if not g.user:
        abort(403)

    # Create permission is sufficient to submit.
    # No separate approval-route configuration is required.

    require(module, "create")

    # Preserve the original validation, database
    # transaction, notifications and approval workflow.

    return _sl_free_previous_insert(
        module,
        table,
        data
    )


# --- OPTIONAL APPROVAL STAGES POLICY (app.py L22433-L22452) ---
def sl_optional_stages(uid):

    if not uid:
        return False

    policy = row("""
        SELECT allow_optional
        FROM sl_approval_policy
        WHERE user_id=?
    """, (uid,))

    return bool(
        policy and policy["allow_optional"]
    )


# --- ALL APPROVAL PEOPLE FOR TEAM PICKER (app.py L26026-L26062) ---
def sl_all_approval_people():

    if not g.user:
        return []

    return rows("""
        SELECT
            id,
            name,
            COALESCE(
                NULLIF(department,''),
                'General'
            ) AS department,
            COALESCE(
                NULLIF(designation,''),
                'Employee'
            ) AS designation
        FROM users
        WHERE status='Approved'
        AND role='Employee'
        AND id!=?
        ORDER BY department,name
    """, (g.user["id"],))
