from flask import g

from app.core.database import row, rows
from app.core.permissions import allowed
from app.core.utils import today


# --- CURRENT ATTENDANCE QUERY 
def current_attendance():

    if not allowed("attendance"):
        return None

    return row("""
        SELECT * FROM attendance
        WHERE user_id=? AND attendance_date=?
    """, (g.user["id"], today()))


# --- OPEN ATTENDANCE ENTRIES QUERY 
def sx_open_attendance():

    if not g.user:
        return []

    if not allowed("attendance", "create"):
        return []

    return rows("""

        SELECT

            id,

            attendance_date,

            check_in,

            work_mode,

            entry_method

        FROM attendance

        WHERE user_id=?

        AND check_in IS NOT NULL

        AND check_in!=''

        AND (

            check_out IS NULL

            OR check_out=''

        )

        ORDER BY attendance_date DESC

    """, (g.user["id"],))
