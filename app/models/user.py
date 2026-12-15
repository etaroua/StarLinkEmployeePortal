import re

from flask import abort, g, request

from app.core.database import row, rows
from app.core.permissions import admin


# --- STAFF & SELECTED EMPLOYEE HELPERS 
def staff_list():
    return rows("""
        SELECT id,name,employee_code,department
        FROM users
        WHERE status='Approved'
        ORDER BY name
    """)


def selected_employee():

    if not admin():
        return g.user["id"]

    uid = request.form.get("user_id", type=int)

    if not row("""
        SELECT id FROM users
        WHERE id=? AND status='Approved'
    """, (uid,)):
        abort(400)

    return uid


# --- EMPLOYEE VALIDATION HELPER 
def employee_error(data, password, confirm, exclude_id=0):

    if not re.fullmatch(
        r"[^\s@]+@[^\s@]+\.[^\s@]+",
        data["email"]
    ):
        return "Enter a valid email address."

    if not 10 <= len(password) <= 256:
        return "Password must contain 10 to 256 characters."

    if password != confirm:
        return "Passwords do not match."

    if row("""
        SELECT id FROM users
        WHERE (lower(email)=lower(?)
        OR lower(employee_code)=lower(?))
        AND id!=?
    """, (
        data["email"],
        data["employee_code"],
        exclude_id
    )):
        return "Email or Employee ID already exists."

    return None
