from flask import abort, flash, g, redirect, url_for

from app import app
from app.core.database import row, save
from app.core.decorators import login_required
from app.core.permissions import admin, require
from app.core.security import audit
from app.core.ui import table_page
from app.routes.reports import performance_data


# --- TASK COMPLETION (app.py L6976-L7006) ---
@app.post("/tasks/<int:record_id>/complete")
@login_required
def complete_task(record_id):

    require("tasks", "edit")

    item = row(
        "SELECT * FROM tasks WHERE id=?",
        (record_id,)
    )

    if not item:
        abort(404)

    if not admin() and item["user_id"] != g.user["id"]:
        abort(403)

    if item["status"] not in {"Pending", "In Progress"}:
        abort(400)

    save("""
        UPDATE tasks SET status='Completed'
        WHERE id=?
        AND status IN ('Pending','In Progress')
    """, (record_id,))

    audit(f"Completed task #{record_id}")

    flash("Task completed.")

    return redirect(url_for("module_page", module="tasks"))


# --- TASK PERFORMANCE (app.py L7637-L7653) ---
@app.route("/task-performance")
@login_required
def task_performance():

    require("task-performance")
    require("tasks")

    return table_page(
        "Task Performance",
        performance_data(),
        [
            ("Employee", "employee_name"),
            ("Total Tasks", "total"),
            ("Completed", "completed"),
            ("Completion %", "task_score")
        ]
    )
