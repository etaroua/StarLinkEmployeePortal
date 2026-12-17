from flask import abort, g, request

from app import app
from app.core.database import row, rows
from app.core.decorators import login_required
from app.core.permissions import admin, allowed, require
from app.core.ui import TABLE, page
from app.models.user import staff_list


# --- EMPLOYEE TIMELINE (app.py L7810-L7931) ---
@app.route("/timeline")
@login_required
def timeline():

    require("timeline")

    uid = (
        request.args.get("employee", g.user["id"], type=int)
        if admin() else g.user["id"]
    )

    employee = row(
        "SELECT id,name FROM users WHERE id=?",
        (uid,)
    )

    if not employee:
        abort(404)

    events = []

    for item in rows("""
        SELECT module,title,created_at
        FROM employee_records WHERE user_id=?
    """, (uid,)):

        if not admin():

            if item["module"] == "hr-notes":
                continue

            if not allowed(item["module"]):
                continue

        events.append({
            "event": item["module"].replace("-", " ").title()
            + ": " + item["title"],
            "date": item["created_at"]
        })

    if allowed("tasks"):

        for item in rows("""
            SELECT title,created_at FROM tasks WHERE user_id=?
        """, (uid,)):

            events.append({
                "event": "Task: " + item["title"],
                "date": item["created_at"]
            })

    if allowed("documents"):

        for item in rows("""
            SELECT title,uploaded_at FROM documents WHERE user_id=?
        """, (uid,)):

            events.append({
                "event": "Document: " + item["title"],
                "date": item["uploaded_at"]
            })

    if admin():

        for item in rows("""
            SELECT action,created_at FROM audit_logs
            WHERE user_id=? ORDER BY id DESC LIMIT 500
        """, (uid,)):

            events.append({
                "event": item["action"],
                "date": item["created_at"]
            })

    events.sort(
        key=lambda item: item["date"] or "",
        reverse=True
    )

    return page("Timeline", """

    <h1>Employee Timeline</h1>

    <p class="muted">{{ employee.name }}</p>

    {% if admin() %}

    <div class="card">

    <form method="get">

    <label>Select Employee</label>

    <select name="employee" onchange="this.form.submit()">

    {% for item in staff %}

    <option value="{{ item.id }}"
    {{ 'selected' if item.id==employee.id else '' }}>
    {{ item.name }}
    </option>

    {% endfor %}

    </select>

    </form>

    </div>

    {% endif %}

    """ + TABLE,
        employee=employee,
        staff=staff_list() if admin() else [],
        table_title="Employee Activity",
        records=events,
        columns=[
            ("Activity", "event"),
            ("Date", "date")
        ]
    )
