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

    <div class="workforce-stat-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;margin:20px 0">

    {% for label,value in statistics %}

    <article class="workforce-stat-card" style="min-width:0;padding:20px;background:var(--surface,#fff);border:1px solid var(--border,#e5e5e5);border-radius:10px;box-shadow:0 2px 8px rgba(0,0,0,.04)">
      <div style="font-size:13px;font-weight:600;color:var(--text-secondary,#666);letter-spacing:.02em">{{ label }}</div>
      <div style="font-size:30px;line-height:1.2;font-weight:700;color:var(--text,#111);margin-top:8px;font-variant-numeric:tabular-nums">{{ value }}</div>
    </article>

    {% endfor %}

    </div>

    <div class="card">

    <div class="toolbar">
    <h2>Employee Directory</h2>
    {{ search() }}
    </div>

    <div class="table-wrap">
    <style>
      .workforce-directory-table th,.workforce-directory-table td{vertical-align:middle!important}
      .workforce-directory-table tbody tr:hover{background:#fafafa}
      .workforce-directory-table td:last-child{padding-top:12px!important;padding-bottom:12px!important}
      .workforce-directory-table td:last-child .btn{border-radius:6px}
      .workforce-directory-table td:first-child a:hover{text-decoration:underline!important;color:#493669!important}
      @media(max-width:900px){.workforce-directory-table{min-width:1100px}}
    </style>

    <table class="workforce-directory-table" style="width:100%;min-width:900px;table-layout:fixed;border-collapse:separate;border-spacing:0">
    <colgroup>
      <col style="width:25%"><col style="width:13%"><col style="width:15%"><col style="width:15%"><col style="width:16%"><col style="width:16%">
    </colgroup>

    <thead>
    <tr>
    <th>Employee</th>
    <th>Employee ID</th>
    <th>Department</th>
    <th>Designation</th>
    <th>Joining Date</th>
    <th>Status</th>
    </tr>
    </thead>

    <tbody>

    {% for employee in employees %}

    <tr>

    <td style="vertical-align:middle">
      <a href="{{ url_for('employee_edit',user_id=employee.id) }}" style="display:inline-block;color:var(--text,#111);font-weight:700;text-decoration:none;border-radius:3px">
        {{ employee.name }}
      </a>
      <div class="muted" style="margin-top:3px;font-size:12px;overflow-wrap:anywhere">{{ employee.email }}</div>
    </td>

    <td>{{ employee.employee_code }}</td>
    <td>{{ employee.department }}</td>
    <td>{{ employee.designation }}</td>
    <td>{{ employee.joining_date or '—' }}</td>
    <td>{{ badge(employee.status) }}</td>



    </tr>

    {% else %}

    <tr>
    <td colspan="6" class="empty">No employees registered.</td>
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

    return redirect(url_for("employee_edit", user_id=user_id))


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

            return redirect(url_for("employee_edit", user_id=user_id))

    return page("Edit Employee", """

    <div class="page-heading">
      <div>
        <div class="muted" style="margin-bottom:5px"><a href="{{ url_for('workforce') }}">Workforce Management</a> / Employee Profile</div>
        <h1>{{ employee.name }}</h1>
        <p class="muted">{{ employee.email }} · Employee ID {{ employee.employee_code }}</p>
      </div>
      <a class="btn btn-light" href="{{ url_for('workforce') }}">Back to Directory</a>
    </div>

    <section class="card" style="display:flex;align-items:center;justify-content:space-between;gap:18px;flex-wrap:wrap">
      <div>
        <h2 style="margin-bottom:5px">HR controls</h2>
        <div class="muted">Current account status: {{ badge(employee.status) }}</div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <a class="btn btn-purple" href="{{ url_for('permissions',employee=employee.id) }}">Manage Permissions</a>
        <a class="btn btn-light" href="{{ url_for('timeline',employee=employee.id) }}">View Timeline</a>
        <form method="post" action="{{ url_for('employee_status',user_id=employee.id) }}" style="display:flex;align-items:center;gap:8px;margin:0">
          {{ token() }}
          <select name="status" aria-label="Employee account status" style="min-height:38px;padding:7px 10px;border:1px solid #d1d5db;border-radius:6px">
            {% for status in ['Pending','Approved','Rejected','Disabled'] %}
            <option {{ 'selected' if status==employee.status else '' }}>{{ status }}</option>
            {% endfor %}
          </select>
          <button class="btn" style="min-height:38px">Save Status</button>
        </form>
      </div>
    </section>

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
