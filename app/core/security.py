import re
import hmac
import secrets
import hashlib
import getpass

from flask import abort, flash, g, redirect, request, session, url_for
from werkzeug.security import generate_password_hash

from app import app
from app.core.database import insert, row, rows, save
from app.core.utils import stamp


# --- CORE SECURITY HELPERS 
def field(name, limit=5000):
    return request.form.get(name, "").strip()[:limit]


def csrf():

    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(32)

    return session["csrf"]


def signature(password_hash):
    return hashlib.sha256(password_hash.encode()).hexdigest()


def audit(action):

    insert("audit_logs", {
        "user_id": g.user["id"] if g.user else None,
        "action": action,
        "created_at": stamp()
    })


# --- REQUEST AUTH & CSRF HOOK 
@app.before_request
def load_user():

    g.user = None
    g.permissions = {}

    if session.get("user_id"):

        user = row(
            "SELECT * FROM users WHERE id=?",
            (session["user_id"],)
        )

        if (
            user
            and user["status"] == "Approved"
            and session.get("auth_signature")
            == signature(user["password"])
        ):

            g.user = user

            g.permissions = {
                item["module"]: dict(item)
                for item in rows("""
                    SELECT * FROM access_control
                    WHERE user_id=?
                """, (user["id"],))
            }

        else:
            session.clear()

    if request.method == "POST":

        expected = session.get("csrf", "")
        supplied = request.form.get("csrf", "")

        if not expected or not hmac.compare_digest(
            expected, supplied
        ):
            abort(400)

    if (
        g.user
        and g.user["must_change_password"]
        and request.endpoint not in {
            "password_settings", "logout"
        }
    ):
        return redirect(url_for("password_settings"))


# --- SECURITY HEADERS 
@app.after_request
def security_headers(response):

    response.headers["X-Content-Type-Options"] = "nosniff"

    response.headers["X-Frame-Options"] = "DENY"

    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=()"

    response.headers["Cache-Control"] = "no-store"

    return response


# --- HR ADMIN PASSWORD RESET
def reset_admin_password():

    administrator = row("""
        SELECT id,email FROM users
        WHERE role='Admin'
        ORDER BY id LIMIT 1
    """)

    if not administrator:

        print("Administrator account not found.")
        return

    password = getpass.getpass(
        "Enter new HR administrator password: "
    )

    confirm = getpass.getpass(
        "Confirm password: "
    )

    if not password or password != confirm:

        print("Passwords do not match.")
        return

    save("""
        UPDATE users
        SET password=?,status='Approved',
        must_change_password=0
        WHERE id=? AND role='Admin'
    """, (
        generate_password_hash(password),
        administrator["id"]
    ))

    print("HR password reset successfully.")
    print("Email:", administrator["email"])


# --- PASSWORD REQUIREMENTS & ENFORCEMENT 
SL_PASSWORD_MINIMUM = 12
SL_PASSWORD_MAXIMUM = 128


def sl_password_error(password):

    if not SL_PASSWORD_MINIMUM <= len(password) <= SL_PASSWORD_MAXIMUM:

        return "Password must contain 12 to 128 characters."

    if not re.fullmatch(r"[\x21-\x7E]+", password):

        return (
            "Use English letters, numbers and "
            "symbols without spaces."
        )

    if not re.search(r"[0-9]", password):

        return "Password must contain at least one number."

    if not re.search(r"[a-z]", password):

        return "Password must contain a lowercase letter."

    if not re.search(r"[A-Z]", password):

        return "Password must contain an uppercase letter."

    if not re.search(r"[^A-Za-z0-9]", password):

        return "Password must contain a special character."

    return None


# =========================================================
# SERVER-SIDE PASSWORD ENFORCEMENT
# =========================================================

@app.before_request
def sl_validate_new_passwords():

    if request.method != "POST":

        return

    protected_endpoints = {

        "signup",

        "add_employee",

        "employee_reset_password",

        "password_settings",

        "hr_reset_account_password",

        "sl_hr_password_reset"

    }

    if request.endpoint not in protected_endpoints:

        return

    password = request.form.get(
        "new_password"
    )

    if password is None:

        password = request.form.get(
            "password", ""
        )

    confirm = request.form.get(
        "confirm_password",
        request.form.get("confirm", "")
    )

    error = sl_password_error(password)

    if not error and password != confirm:

        error = "Passwords do not match."

    if not error:

        return

    flash(error, "error")

    if request.endpoint == "employee_reset_password":

        return redirect(

            url_for(
                "employee_edit",
                user_id=request.view_args["user_id"]
            )

        )

    return redirect(

        url_for(
            request.endpoint,
            **(request.view_args or {})
        )

    )