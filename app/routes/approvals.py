from flask import url_for

from app import app
from app.core.database import count, rows
from app.core.decorators import admin_required

# Pending cross-module imports (to be wired as their source modules are extracted):
# - MODULES 


# --- CENTRAL APPROVAL CENTER
@app.route("/approvals")
@admin_required
def approvals():

    pending = [{
        "label": "Employee Registrations",
        "value": count("""
            SELECT COUNT(*) FROM users
            WHERE role='Employee' AND status='Pending'
        """),
        "link": url_for("workforce")
    }]

    for module, config in MODULES.items():

        if module == "attendance":
            continue

        sql = (
            f"SELECT COUNT(*) FROM {config['table']} "
            "WHERE status IN ('Pending','Open')"
        )

        args = []

        if config["table"] == "employee_records":

            sql += " AND module=?"
            args.append(module)

        pending.append({
            "label": config["title"],
            "value": count(sql, args),
            "link": url_for("module_page", module=module)
        })

    return page("Approvals", """

    <h1>Central Approval Center</h1>

    <p class="muted">
    Review outstanding employee requests.
    </p>

    <div class="stat-grid">

    {% for item in pending %}

    <a class="stat" href="{{ item.link }}">

    <strong>{{ item.label }}</strong>
    <div class="stat-number">{{ item.value }}</div>
    <p class="muted">Awaiting review</p>

    </a>

    {% endfor %}

    </div>

    """, pending=pending)


def approval_data(approved_only=False):

    sql = """
        SELECT h.*,u.name AS employee_name,
        a.name AS reviewer
        FROM approval_history h
        LEFT JOIN users u ON u.id=h.employee_id
        LEFT JOIN users a ON a.id=h.decided_by
    """

    if approved_only:

        sql += """
            WHERE h.decision IN
            ('Approved','Verified','Completed','Resolved')
        """

    return rows(sql + " ORDER BY h.id DESC")


APPROVAL_COLUMNS = [
    ("Module", "module"),
    ("Record ID", "record_id"),
    ("Employee", "employee_name"),
    ("Decision", "decision"),
    ("Reviewed By", "reviewer"),
    ("Date", "created_at")
]


@app.route("/approval-history")
@admin_required
def approval_history():

    return table_page(
        "Approval History",
        approval_data(),
        APPROVAL_COLUMNS
    )


@app.route("/approved")
@admin_required
def approved():

    return table_page(
        "Approved Requests",
        approval_data(True),
        APPROVAL_COLUMNS
    )
