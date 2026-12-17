import hmac as slp_hmac
import time as slp_clock

from flask import abort, session, url_for

from app.core.database import row, rows
from app.core.security import signature
from app.services.employee_service import profile_required
from app.services.permission_service import MX_PAGES, MX_PREFIX, mx_real_admin


# --- PENDING EMPLOYEE PROFILE SESSION (app.py L34696-L34768) ---
def slp_pending_session(employee):

    session.clear()

    session["slp_pending_id"] = employee["id"]

    session["slp_pending_signature"] = signature(
        employee["password"]
    )

    session["slp_pending_created"] = int(
        slp_clock.time()
    )


def slp_pending_employee():

    uid = session.get("slp_pending_id")

    if not uid:

        return None

    created = session.get(
        "slp_pending_created", 0
    )

    if slp_clock.time() - created > 1800:

        session.clear()

        return None

    employee = row("""

        SELECT *

        FROM users

        WHERE id=?

    """, (uid,))

    if not employee:

        session.clear()

        return None

    if employee["status"] not in (
        "Pending", "Approved"
    ):

        session.clear()

        return None

    expected = signature(employee["password"])

    supplied = session.get(
        "slp_pending_signature", ""
    )

    if not slp_hmac.compare_digest(
        expected,
        supplied
    ):

        session.clear()

        return None

    return employee


# --- POST-LOGIN DESTINATION (app.py L36022-L36038) ---
def flf_login_destination(user):

    # Mandatory temporary-password security.

    if user["must_change_password"]:

        return url_for("password_settings")

    # New users must fill in their information first.

    if profile_required(user):

        return url_for("profile_details")

    # Existing users go directly to My Profile.

    return url_for("profile")


# --- ELEVATED ACCOUNT PROTECTION (app.py L39623-L39680) ---
def mx_protect_account(uid):

    if mx_real_admin():
        return

    if not uid:
        abort(400)

    target = row("""
        SELECT id,role
        FROM users
        WHERE id=?
    """, (uid,))

    if not target:
        abort(404)

    if target["role"] == "Admin":
        abort(
            403,
            description=(
                "Only full administrators may modify "
                "another administrator's account."
            )
        )

    # Prevent password reset or account editing from
    # being used to take over an elevated account.

    for permission in rows("""
        SELECT module,can_view
        FROM access_control
        WHERE user_id=?
        AND can_view=1
    """, (uid,)):

        key = permission["module"]

        if not key.startswith(MX_PREFIX):
            continue

        config = MX_PAGES.get(
            key[len(MX_PREFIX):]
        )

        if (
            config
            and config["administrative"]
        ):
            abort(
                403,
                description=(
                    "This account has delegated "
                    "administrative access. "
                    "A full administrator must "
                    "manage its credentials."
                )
            )
