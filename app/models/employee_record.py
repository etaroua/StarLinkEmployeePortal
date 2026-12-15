from datetime import time

from flask import abort, g

from app import app
from app.core.database import row, rows
from app.core.permissions import admin, allowed, require

# Pending cross-module import (to be wired when app/core/modules.py is extracted):


# --- GENERIC MODULE SECURITY 
def get_module(module):

    config = MODULES.get(module)

    if not config:
        abort(404)

    if config["hr_only"] and not admin():
        abort(403)

    return config


def validate_record(module, data):

    for start, end in [
        ("start_date", "end_date"),
        ("record_date", "end_date")
    ]:

        if data.get(start) and data.get(end):

            if data[end] < data[start]:
                abort(400)

    if module in {"performance", "kpi"}:

        if data.get("amount", 0) > 100:
            abort(400)

    if module in {"timesheets", "extra-work"}:

        if not 0 < data.get("amount", 0) <= 24:
            abort(400)

    if module == "attendance" and data.get("check_out"):

        if time.fromisoformat(data["check_out"]) < time.fromisoformat(
            data["check_in"]
        ):
            abort(400)


def module_rows(module, employee=None):

    config = get_module(module)

    require(module)

    table = config["table"]

    photo_flags = ""

    if module == "attendance":

        photo_flags = """,
        EXISTS(
            SELECT 1 FROM attendance_photos p
            WHERE p.attendance_id=r.id AND p.action='in'
        ) AS has_in_photo,
        EXISTS(
            SELECT 1 FROM attendance_photos p
            WHERE p.attendance_id=r.id AND p.action='out'
        ) AS has_out_photo
        """

    sql = f"""
        SELECT r.*,u.name AS employee_name{photo_flags}
        FROM {table} r
        JOIN users u ON u.id=r.user_id
        WHERE 1=1
    """

    args = []

    if table == "employee_records":

        sql += " AND r.module=?"
        args.append(module)

    if not admin():

        sql += " AND r.user_id=?"
        args.append(g.user["id"])

    elif employee is not None:

        sql += " AND r.user_id=?"
        args.append(employee)

    return rows(sql + " ORDER BY r.id DESC", args)




def can_modify(module, item, action):

    if action not in ("edit", "delete"):
        return False

    if not allowed(module, action):
        return False

    # HR has complete access.
    if admin():
        return True

    # Employees can modify their own records
    # only when HR grants permission.
    return item["user_id"] == g.user["id"]


def owned_record(module, record_id, action="view"):

    config = get_module(module)

    require(module, action)

    table = config["table"]

    sql = f"SELECT * FROM {table} WHERE id=?"

    args = [record_id]

    if table == "employee_records":

        sql += " AND module=?"
        args.append(module)

    item = row(sql, args)

    if not item:
        abort(404)

    if not admin() and item["user_id"] != g.user["id"]:
        abort(403)

    if action in {"edit", "delete"}:

        if not can_modify(module, item, action):
            abort(403)

    return item


app.jinja_env.globals["can_modify"] = can_modify
