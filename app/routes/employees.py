import re
import sqlite3

from flask import abort, flash, g, redirect, request, url_for
from werkzeug.security import generate_password_hash

from app import app
from app.core.database import db, row, rows, save
from app.core.decorators import admin_required
from app.core.modules import F, MODULES
from app.core.permissions import ACTION_COLUMNS, PERMISSION_NAMES, save_permissions
from app.core.security import audit, field
from app.core.ui import page
from app.core.utils import stamp, today
from app.models.user import employee_error
from app.services.approval_service import decision
from app.services.employee_service import employee_fields, validate_fields
from app.services.permission_service import default_workflow_permissions


# --- ADD EMPLOYEE (app.py L4100-L4377) ---
@app.route("/employees/add", methods=["GET", "POST"])
@admin_required
def add_employee():

    fields = employee_fields() + [
        F("status", "Account Status", "select", True, [
            "Approved", "Pending", "Disabled"
        ])
    ]

    roles_data = rows(
        "SELECT id,name FROM job_roles ORDER BY name"
    )

    values = {
        "status": "Approved",
        "joining_date": today()
    }

    current = default_workflow_permissions()

    if request.method == "POST":

        values = validate_fields(fields)

        values["email"] = values["email"].lower()

        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        role_id = request.form.get("role_id", type=int)

        error = employee_error(
            values, password, confirm
        )

        if role_id is not None:

            if not row(
                "SELECT id FROM job_roles WHERE id=?",
                (role_id,)
            ):
                error = "Invalid job role."

        for module in PERMISSION_NAMES:

            current[module] = {
                "can_" + action: int(
                    request.form.get(
                        module + "_" + action
                    ) == "1"
                )
                for action in ACTION_COLUMNS
            }

        if error:

            flash(error, "error")

        else:

            connection = db()

            try:

                connection.execute("BEGIN IMMEDIATE")

                if connection.execute("""
                    SELECT id FROM users
                    WHERE lower(email)=lower(?)
                    OR lower(employee_code)=lower(?)
                """, (
                    values["email"],
                    values["employee_code"]
                )).fetchone():
                    raise ValueError("Duplicate employee.")

                uid = connection.execute("""

                    INSERT INTO users
                    (
                        name,email,password,employee_code,
                        department,designation,phone,
                        role,status,created_at,joining_date,
                        must_change_password
                    )

                    VALUES (?,?,?,?,?,?,?,
                        'Employee',?,?,?,1)

                """, (
                    values["name"],
                    values["email"],
                    generate_password_hash(password),
                    values["employee_code"],
                    values["department"],
                    values["designation"],
                    values["phone"],
                    values["status"],
                    stamp(),
                    values["joining_date"] or None
                )).lastrowid

                if role_id is not None:

                    connection.execute("""
                        INSERT INTO employee_roles
                        (user_id,role_id)
                        VALUES (?,?)
                    """, (uid, role_id))

                save_permissions(uid, connection)

                connection.execute("""
                    INSERT INTO audit_logs
                    (user_id,action,created_at)
                    VALUES (?,?,?)
                """, (
                    g.user["id"],
                    f"HR created employee #{uid}",
                    stamp()
                ))

                connection.execute("""
                    INSERT INTO approval_history
                    (
                        module,record_id,employee_id,
                        decision,decided_by,created_at
                    )
                    VALUES (?,?,?,?,?,?)
                """, (
                    "Employee Registration",
                    uid,
                    uid,
                    values["status"],
                    g.user["id"],
                    stamp()
                ))

                connection.commit()

                flash(
                    "Employee account created successfully. "
                    "The employee must change the temporary "
                    "password at first login."
                )

                return redirect(url_for("workforce"))

            except (sqlite3.IntegrityError, ValueError):

                connection.rollback()

                flash(
                    "Email or Employee ID already exists.",
                    "error"
                )

    return page("Add Employee", """

    <div class="page-heading">

    <div>
    <h1>Add New Employee</h1>
    <p class="muted">
    Create employee accounts and assign individual permissions.
    </p>
    </div>

    <a class="btn btn-light" href="{{ url_for('workforce') }}">
    Back to Workforce
    </a>

    </div>

    <form method="post">

    {{ token() }}

    <div class="card">

    <h2>Employee Information</h2>

    <div class="form-grid">

    {% for f in fields %}
    {{ input_field(f,values.get(f.name,'')) }}
    {% endfor %}

    <div class="form-group">

    <label>Job Role</label>

    <select name="role_id">

    <option value="">Not Assigned</option>

    {% for role in roles_data %}
    <option value="{{ role.id }}">
    {{ role.name }}
    </option>
    {% endfor %}

    </select>

    </div>

    <div class="form-group">
    <label>Temporary Password</label>
    <input type="password" name="password"
    minlength="10" maxlength="256"
    autocomplete="new-password" required>
    </div>

    <div class="form-group">
    <label>Confirm Temporary Password</label>
    <input type="password" name="confirm"
    autocomplete="new-password" required>
    </div>

    </div>

    <p class="muted">
    Employees must change their temporary password
    when they sign in for the first time.
    Job roles do not grant HR administrator privileges.
    </p>

    </div>

    <div class="card">

    <div class="toolbar">

    <h2>Employee Access Permissions</h2>

    <div class="inline">

    <button type="button" class="btn btn-light"
    onclick="allViews(true)">
    Allow All Views
    </button>

    <button type="button" class="btn btn-red"
    onclick="allViews(false)">
    Revoke All
    </button>

    </div>

    </div>

    <p class="muted">
    Core employee services are selected by default. HR can change these permissions.
    Select only the access this employee requires.
    </p>

    {{ permission_matrix(names,current) }}

    </div>

    <button class="btn btn-purple">
    + Create Employee Account
    </button>

    <a class="btn btn-light" href="{{ url_for('workforce') }}">
    Cancel
    </a>

    </form>

    """,
        fields=fields,
        roles_data=roles_data,
        values=values,
        names=PERMISSION_NAMES,
        current=current
    )


# --- WORKFORCE MANAGEMENT & EMPLOYEE ADMIN (app.py L5164-L5528) ---
@app.route("/employees")
@app.route("/WorkforceManagement")
@admin_required
def workforce():

    employees = rows("""
        SELECT * FROM users
        WHERE role='Employee'
        ORDER BY id DESC
    """)

    statistics = [
        ("Registered", len(employees)),
        ("Approved", sum(
            x["status"] == "Approved" for x in employees
        )),
        ("Pending", sum(
            x["status"] == "Pending" for x in employees
        )),
        ("Disabled", sum(
            x["status"] == "Disabled" for x in employees
        ))
    ]

    return page("Workforce Management", """

    <div class="page-heading">

    <div>
    <h1>Workforce Management</h1>
    <p class="muted">
    Manage employees, departments and individual access.
    </p>
    </div>

    <div class="inline">

    <a class="btn" href="{{ url_for('add_employee') }}">
    + Add Employee
    </a>

    <a class="btn btn-purple" href="{{ url_for('permissions') }}">
    Manage Permissions
    </a>

    </div>

    </div>

    <div class="stat-grid">

    {% for label,value in statistics %}

    <div class="stat">
    {{ label }}
    <div class="stat-number">{{ value }}</div>
    </div>

    {% endfor %}

    </div>

    <div class="card">

    <div class="toolbar">
    <h2>Employee Directory</h2>
    {{ search() }}
    </div>

    <div class="table-wrap">

    <table>

    <thead>
    <tr>
    <th>Employee</th>
    <th>Employee ID</th>
    <th>Department</th>
    <th>Designation</th>
    <th>Joining Date</th>
    <th>Status</th>
    <th>HR Controls</th>
    </tr>
    </thead>

    <tbody>

    {% for employee in employees %}

    <tr>

    <td>
    <strong>{{ employee.name }}</strong>
    <div class="muted">{{ employee.email }}</div>
    </td>

    <td>{{ employee.employee_code }}</td>
    <td>{{ employee.department }}</td>
    <td>{{ employee.designation }}</td>
    <td>{{ employee.joining_date or '—' }}</td>
    <td>{{ badge(employee.status) }}</td>

    <td>

    <div class="inline">

    <a class="btn btn-small btn-light"
    href="{{ url_for('employee_edit',user_id=employee.id) }}">
    Edit Profile
    </a>

    <a class="btn btn-small btn-purple"
    href="{{ url_for('permissions',employee=employee.id) }}">
    Permissions
    </a>

    <a class="btn btn-small btn-light"
    href="{{ url_for('timeline',employee=employee.id) }}">
    Timeline
    </a>

    </div>

    <br><br>

    <form method="post" class="inline"
    action="{{ url_for('employee_status',user_id=employee.id) }}">

    {{ token() }}

    <select name="status">

    {% for status in ['Pending','Approved','Rejected','Disabled'] %}

    <option {{ 'selected' if status==employee.status else '' }}>
    {{ status }}
    </option>

    {% endfor %}

    </select>

    <button class="btn btn-small">Save Access</button>

    </form>

    </td>

    </tr>

    {% else %}

    <tr>
    <td colspan="7" class="empty">No employees registered.</td>
    </tr>

    {% endfor %}

    </tbody>
    </table>
    </div>
    </div>

    """, employees=employees, statistics=statistics)


@app.post("/employees/<int:user_id>/status")
@admin_required
def employee_status(user_id):

    if not row("""
        SELECT id FROM users
        WHERE id=? AND role='Employee'
    """, (user_id,)):
        abort(404)

    status = field("status")

    if status not in {
        "Approved", "Pending", "Rejected", "Disabled"
    }:
        abort(400)

    save("""
        UPDATE users SET status=?
        WHERE id=? AND role='Employee'
    """, (status, user_id))

    decision("Employee Registration", user_id, user_id, status)

    flash("Employee account status updated.")

    return redirect(url_for("workforce"))


@app.route("/employee/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def employee_edit(user_id):

    employee = row("""
        SELECT * FROM users
        WHERE id=? AND role='Employee'
    """, (user_id,))

    if not employee:
        abort(404)

    fields = employee_fields()

    if request.method == "POST":

        data = validate_fields(fields)

        data["email"] = data["email"].lower()

        if not re.fullmatch(
            r"[^\s@]+@[^\s@]+\.[^\s@]+",
            data["email"]
        ):
            abort(400)

        if row("""
            SELECT id FROM users
            WHERE (lower(email)=lower(?)
            OR lower(employee_code)=lower(?))
            AND id!=?
        """, (
            data["email"],
            data["employee_code"],
            user_id
        )):

            flash("Email or Employee ID already exists.", "error")

        else:

            keys = list(data)

            save(
                "UPDATE users SET "
                + ",".join(k + "=?" for k in keys)
                + " WHERE id=? AND role='Employee'",
                [data[k] for k in keys] + [user_id]
            )

            audit(f"Edited employee #{user_id}")

            flash("Employee profile updated.")

            return redirect(url_for("workforce"))

    return page("Edit Employee", """

    <h1>{{ employee.name }}</h1>

    <p class="muted">{{ employee.email }}</p>

    <div class="card">

    <h2>Employment Information</h2>

    <form method="post">

    {{ token() }}

    <div class="form-grid">

    {% for f in fields %}
    {{ input_field(f,employee[f.name]) }}
    {% endfor %}

    </div>

    <button class="btn">Save Employee</button>

    </form>

    </div>

    <div class="card">

    <h2>Reset Employee Password</h2>

    <form method="post"
    action="{{ url_for('employee_reset_password',user_id=employee.id) }}">

    {{ token() }}

    <div class="form-grid">

    <div class="form-group">
    <label>New Temporary Password</label>
    <input type="password" name="password" minlength="10" required>
    </div>

    <div class="form-group">
    <label>Confirm Password</label>
    <input type="password" name="confirm" required>
    </div>

    </div>

    <button class="btn btn-purple">Reset Password</button>

    </form>

    </div>

    <div class="card">

    <h2>Employee Records</h2>

    <div class="metro-grid">

    {% for key,config in modules.items() %}

    <a class="metro-tile"
    href="{{ url_for('module_page',module=key,employee=employee.id) }}">

    <div class="metro-icon {{ config.color }}">
    {{ icon(config.icon) }}
    </div>

    <div class="metro-title">{{ config.title }}</div>

    </a>

    {% endfor %}

    </div>
    </div>

    """, employee=employee, fields=fields, modules=MODULES)


@app.post("/employee/<int:user_id>/reset-password")
@admin_required
def employee_reset_password(user_id):

    if not row("""
        SELECT id FROM users
        WHERE id=? AND role='Employee'
    """, (user_id,)):
        abort(404)

    password = request.form.get("password", "")
    confirm = request.form.get("confirm", "")

    if password != confirm or not 10 <= len(password) <= 256:

        flash("Invalid password or passwords do not match.", "error")

    else:

        save("""
            UPDATE users
            SET password=?,must_change_password=1
            WHERE id=? AND role='Employee'
        """, (generate_password_hash(password), user_id))

        audit(f"HR reset employee password #{user_id}")

        flash("Employee password reset successfully.")

    return redirect(url_for("employee_edit", user_id=user_id))
