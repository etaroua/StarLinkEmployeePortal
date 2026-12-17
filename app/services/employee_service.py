import math
from datetime import time

from flask import abort, g, request

from app.core.database import row, rows
from app.core.modules import F
from app.core.permissions import allowed, require
from app.core.security import field
from app.core.utils import valid_date


# --- DEPARTMENTS, EMPLOYEE FIELDS & VALIDATION (app.py L3905-L3969) ---
def department_names():

    return [
        item["name"]
        for item in rows(
            "SELECT name FROM departments ORDER BY name"
        )
    ]


def employee_fields():

    return [
        F("name", "Full Name"),
        F("email", "Company Email", "email"),
        F("employee_code", "Employee ID"),
        F("phone", "Phone Number", "tel", False),
        F("department", "Department",
          "select", True, department_names()),
        F("designation", "Designation"),
        F("joining_date", "Joining Date", "date", False)
    ]


def validate_fields(fields):

    data = {}

    for f in fields:

        value = field(f["name"])

        if f["required"] and not value:
            abort(400)

        if f["kind"] == "select":
            if value not in f["options"]:
                abort(400)

        elif f["kind"] == "date":
            if value and not valid_date(value):
                abort(400)

        elif f["kind"] == "time":
            if value:
                try:
                    time.fromisoformat(value)
                except ValueError:
                    abort(400)

        elif f["kind"] == "number":
            try:
                value = float(value or 0)
            except ValueError:
                abort(400)

            if not math.isfinite(value):
                abort(400)

            if not 0 <= value <= 1000000:
                abort(400)

        data[f["name"]] = value

    return data


# --- PROFILE PHOTO CHECKS (app.py L9205-L9219) ---
def has_profile_photo(uid):

    return bool(

        row("""

            SELECT user_id

            FROM profile_photos

            WHERE user_id=?

        """, (uid,))

    )


# --- PROFILE FIELDS & COMPLETION CHECK (app.py L12456-L12474, L12483-L12517) ---
PROFILE_FIELDS = (

    ("name", "Full Name", "text", 150),

    ("email", "Company Email", "email", 200),

    ("employee_code", "Employee ID", "text", 60),

    ("designation", "Designation", "text", 150),

    ("department", "Department", "text", 150),

    ("project", "Assigned Project (if any)", "text", 200),

    ("joining_date", "Joining Date", "date", 10),

    ("phone", "Phone Number", "tel", 30),

)


def required_profile_photo_exists(uid):

    return bool(row("""

        SELECT user_id
        FROM profile_photos
        WHERE user_id=?
        AND length(jpeg)>0

    """, (uid,)))


def profile_required(user):

    # Initial profile setup must be completed.

    if not user["profile_completed_at"]:
        return True

    # Every mandatory field must contain information.

    for key, label, kind, limit in PROFILE_FIELDS:

        if key == "project":
            continue

        if not str(user[key] or "").strip():
            return True

    # Profile photograph is mandatory.

    if not required_profile_photo_exists(user["id"]):
        return True

    return False


# --- STREAMLINED ONBOARDING PHOTO CHECK (app.py L19376-L19388) ---
def account_has_profile_picture(uid):

    return bool(row("""

        SELECT user_id

        FROM profile_photos

        WHERE user_id=?

        AND length(jpeg)>0

    """, (uid,)))


# --- COMPANY RECORD ACCESS & EMPLOYEE SELECTION (app.py L43578-L43609, L43654-L43712) ---
def sen_real_admin():

    return bool(
        g.user
        and g.user["role"] == "Admin"
    )


def sen_can_choose(module):

    if not g.user:
        return False

    if not allowed(module, "create"):
        return False

    if sen_real_admin():
        return True

    permissions = getattr(
        g, "permissions", {}
    )

    company = permissions.get(
        "mx:company:" + module
    )

    company = dict(company) if company else {}

    return bool(
        company.get("can_view")
    )


def sen_employee_id(module):

    if not g.user:
        abort(403)

    require(module, "create")

    # Employees without company-wide access
    # can create records only for themselves.

    if not sen_can_choose(module):

        submitted_id = request.form.get(
            "user_id", type=int
        )

        if (
            submitted_id is not None
            and submitted_id != g.user["id"]
        ):
            abort(403)

        return g.user["id"]


    # HR and authorized managers must select
    # the employee the record belongs to.

    uid = request.form.get(
        "user_id", type=int
    )

    if not uid:

        abort(
            400,
            description="Please select an employee."
        )

    employee = row("""

        SELECT id, name

        FROM users

        WHERE id=?

        AND status='Approved'

    """, (uid,))

    if not employee:

        abort(
            400,
            description="The selected employee is unavailable."
        )

    return employee["id"]
