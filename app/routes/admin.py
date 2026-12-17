import sqlite3

from flask import abort, flash, redirect, request, url_for

from app import app
from app.core.database import db, insert, row, rows, save
from app.core.decorators import admin_required
from app.core.permissions import PERMISSION_NAMES, save_permissions
from app.core.security import audit, field
from app.core.ui import TABLE, page, table_page
from app.models.user import selected_employee, staff_list


# --- PERMISSIONS MANAGEMENT (app.py L5535-L5718) ---
@app.route("/permissions", methods=["GET", "POST"])
@admin_required
def permissions():

    employees = rows("""
        SELECT id,name,employee_code,status
        FROM users
        WHERE role='Employee'
        ORDER BY name
    """)

    selected = request.args.get("employee", type=int)

    if request.method == "POST":

        selected = request.form.get("user_id", type=int)

        if not row("""
            SELECT id FROM users
            WHERE id=? AND role='Employee'
        """, (selected,)):
            abort(400)

        save_permissions(selected)

        db().commit()

        audit(f"HR updated permissions for employee #{selected}")

        flash("Employee permissions saved.")

        return redirect(url_for("permissions", employee=selected))

    if selected is None and employees:
        selected = employees[0]["id"]

    current = {}

    if selected:

        if not row("""
            SELECT id FROM users
            WHERE id=? AND role='Employee'
        """, (selected,)):
            abort(404)

        current = {
            item["module"]: dict(item)
            for item in rows("""
                SELECT * FROM access_control
                WHERE user_id=?
            """, (selected,))
        }

    return page("Permissions", """

    <h1>Employee Access Control</h1>

    <p class="muted">
    Only Human Resources can grant or revoke portal permissions.
    </p>

    <div class="card">

    <form method="get">

    <label>Select Employee</label>

    <select name="employee" onchange="this.form.submit()">

    {% for employee in employees %}

    <option value="{{ employee.id }}"
    {{ 'selected' if employee.id==selected else '' }}>

    {{ employee.name }} — {{ employee.employee_code }}
    — {{ employee.status }}

    </option>

    {% endfor %}

    </select>
    </form>
    </div>

    {% if selected %}

    <div class="card">

    <div class="toolbar">

    <h2>Module Permission Matrix</h2>

    <div class="inline">

    <button type="button" class="btn btn-light"
    

    onclick="allViews(true)">Allow All Views</button>

    <button

        type="button"

        class="btn btn-purple"

        onclick="

            allViews(true);

            document.querySelectorAll('[data-action]')
            .forEach(box => {

                if (!box.disabled) {

                    box.checked = true;

                }

            });

        "

    >

        Grant All Permissions

    </button>

    

    <button type="button" class="btn btn-red"
    onclick="allViews(false)">Revoke All</button>

    </div>

    </div>

    <form method="post">

    {{ token() }}

    <input type="hidden" name="user_id" value="{{ selected }}">

    {{ permission_matrix(names,current) }}

    <br>

    <button class="btn btn-purple">
    Save Employee Permissions
    </button>

    </form>

    </div>

    <div class="card">
    <h2>Protected HR Functions</h2>
    <p>
    Employee registration approvals, permission management,
    official HR decisions, confidential notes,
    company-wide reports and audit logs remain HR-only.
    </p>
    </div>

    {% else %}

    <div class="card empty">
    No employee accounts yet.
    <br><br>
    <a class="btn" href="{{ url_for('add_employee') }}">
    + Add Employee
    </a>
    </div>

    {% endif %}

    """,
        employees=employees,
        selected=selected,
        current=current,
        names=PERMISSION_NAMES
    )


# --- DEPARTMENTS MANAGEMENT (app.py L7174-L7258) ---
@app.route("/departments", methods=["GET", "POST"])
@admin_required
def departments():

    if request.method == "POST":

        name = field("name", 100)

        if not name:
            abort(400)

        try:

            insert("departments", {
                "name": name,
                "manager": field("manager", 120),
                "description": field("description")
            })

            audit("Created department: " + name)
            flash("Department created.")

        except sqlite3.IntegrityError:

            db().rollback()
            flash("Department already exists.", "error")

        return redirect(url_for("departments"))

    return page("Departments", """

    <h1>Department Management</h1>

    <div class="card">

    <h2>Create Department</h2>

    <form method="post">

    {{ token() }}

    <div class="form-grid">

    <div class="form-group">
    <label>Department Name</label>
    <input name="name" required>
    </div>

    <div class="form-group">
    <label>Department Manager</label>
    <input name="manager">
    </div>

    </div>

    <div class="form-group">
    <label>Description</label>
    <textarea name="description"></textarea>
    </div>

    <button class="btn">Add Department</button>

    </form>

    </div>

    """ + TABLE,
        table_title="Company Departments",
        records=rows("""
            SELECT d.*,
            (
                SELECT COUNT(*) FROM users u
                WHERE u.department=d.name
                AND u.status='Approved'
                AND u.role='Employee'
            ) AS employees
            FROM departments d ORDER BY d.name
        """),
        columns=[
            ("Department", "name"),
            ("Manager", "manager"),
            ("Employees", "employees"),
            ("Description", "description")
        ]
    )


# --- JOB ROLES & ASSIGNMENTS (app.py L7265-L7412) ---
@app.route("/roles", methods=["GET", "POST"])
@admin_required
def roles():

    if request.method == "POST":

        action = field("action")

        if action == "create":

            name = field("name", 100)

            if not name:
                abort(400)

            try:

                insert("job_roles", {
                    "name": name,
                    "description": field("description")
                })

                audit("Created job role: " + name)
                flash("Job role created.")

            except sqlite3.IntegrityError:

                db().rollback()
                flash("Role already exists.", "error")

        elif action == "assign":

            uid = selected_employee()

            role_id = request.form.get("role_id", type=int)

            if not row(
                "SELECT id FROM job_roles WHERE id=?",
                (role_id,)
            ):
                abort(400)

            save("""
                INSERT INTO employee_roles(user_id,role_id)
                VALUES (?,?)
                ON CONFLICT(user_id)
                DO UPDATE SET role_id=excluded.role_id
            """, (uid, role_id))

            audit(f"Assigned job role to employee #{uid}")

            flash("Job role assigned.")

        else:

            abort(400)

        return redirect(url_for("roles"))

    return page("Roles", """

    <h1>Employee Role Management</h1>

    <p class="muted">
    Job roles are separate from administrator privileges.
    </p>

    <div class="two-columns">

    <div class="card">

    <h2>Create Role</h2>

    <form method="post">

    {{ token() }}

    <input type="hidden" name="action" value="create">

    <div class="form-group">
    <label>Role Name</label>
    <input name="name" required>
    </div>

    <div class="form-group">
    <label>Description</label>
    <textarea name="description"></textarea>
    </div>

    <button class="btn">Create Role</button>

    </form>

    </div>

    <div class="card">

    <h2>Assign Employee Role</h2>

    <form method="post">

    {{ token() }}

    <input type="hidden" name="action" value="assign">

    {{ employee_picker(staff) }}

    <div class="form-group">

    <label>Job Role</label>

    <select name="role_id">

    {% for role in role_list %}
    <option value="{{ role.id }}">{{ role.name }}</option>
    {% endfor %}

    </select>

    </div>

    <button class="btn">Assign Role</button>

    </form>

    </div>

    </div>

    """ + TABLE,
        staff=staff_list(),
        role_list=rows(
            "SELECT * FROM job_roles ORDER BY name"
        ),
        table_title="Employee Role Assignments",
        records=rows("""
            SELECT u.name AS employee_name,
            r.name AS role_name,u.department
            FROM employee_roles e
            JOIN users u ON u.id=e.user_id
            JOIN job_roles r ON r.id=e.role_id
        """),
        columns=[
            ("Employee", "employee_name"),
            ("Role", "role_name"),
            ("Department", "department")
        ]
    )


# --- AUDIT TRAIL (app.py L8586-L8607) ---
@app.route("/AuditTrail")
@app.route("/audit-logs")
@admin_required
def audit_trail():

    return table_page(
        "System Audit Trail",
        rows("""
            SELECT a.*,u.name,u.email
            FROM audit_logs a
            LEFT JOIN users u ON u.id=a.user_id
            ORDER BY a.id DESC LIMIT 1000
        """),
        [
            ("Employee", "name"),
            ("Email", "email"),
            ("Activity", "action"),
            ("Date & Time", "created_at")
        ],
        "Recorded system activities. Audit logs cannot be modified "
        "through the employee portal."
    )
