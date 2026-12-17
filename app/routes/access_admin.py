import hmac as mx_hmac
import secrets

from flask import abort, flash, g, redirect, request, session, url_for
from werkzeug.security import generate_password_hash

from app import app
from app.core.database import db, row, rows
from app.core.decorators import admin_required, login_required
from app.core.permissions import PERMISSION_NAMES
from app.core.security import sl_password_error
from app.core.ui import page
from app.core.utils import stamp
from app.services.auth_service import mx_protect_account
from app.services.permission_service import (
    MX_ACTIONS,
    MX_PAGES,
    MX_PREFIX,
    mx_company,
    mx_granted,
    mx_real_admin,
    mx_write,
)

# NOTE: View-function override belongs in final app/__init__.py wiring:
# - app.view_functions["permissions"] = mx_permissions_page  (app.py L40653)


# --- HR RESET ACCOUNT PASSWORD (app.py L19669-L19984) ---
@app.route(

    "/hr/reset-account-password/<int:uid>",

    methods=["GET", "POST"]

)
@admin_required
def hr_reset_account_password(uid):

    employee = row("""

        SELECT id,name,email,employee_code,role

        FROM users

        WHERE id=?

    """, (uid,))

    if not employee:

        abort(404)

    errors = []

    if request.method == "POST":

        password = request.form.get(
            "new_password", ""
        )

        confirm = request.form.get(
            "confirm_password", ""
        )

        force_change = int(

            request.form.get(
                "force_change"
            ) == "1"

        )

        # HR does not need the employee's current password.

        if not 12 <= len(password) <= 128:

            errors.append(

                "The new password must contain "
                "between 12 and 128 characters."

            )

        if password != confirm:

            errors.append(

                "The passwords do not match."

            )

        if not errors:

            connection = db()

            try:

                connection.execute(
                    "BEGIN IMMEDIATE"
                )

                connection.execute("""

                    UPDATE users

                    SET password=?,

                        must_change_password=?

                    WHERE id=?

                """, (

                    generate_password_hash(password),

                    force_change,

                    uid

                ))

                # Store the action but NEVER the password.

                connection.execute("""

                    INSERT INTO audit_logs

                    (user_id,action,created_at)

                    VALUES (?,?,?)

                """, (

                    g.user["id"],

                    f"HR reset password for account #{uid}",

                    stamp()

                ))

                connection.commit()

            except Exception:

                connection.rollback()

                raise

            # If HR changes their own password,
            # require a new login.

            if uid == g.user["id"]:

                session.clear()

                flash(

                    "Your password has been updated. "
                    "Sign in using your new password."

                )

                return redirect(
                    url_for("login")
                )

            flash(

                "Employee password reset successfully. "
                "Share the temporary password securely."

            )

            return redirect(

                url_for(
                    "hr_employee_profile",
                    uid=uid
                )

            )

    return page(

        "Reset Account Password",

        """

        <div class="card account-reset-card">

            <h1>Reset Employee Password</h1>

            <p class="muted">

                HR administrator access only.
                The employee's current password is not required.

            </p>

            <div class="account-reset-details">

                <strong>{{ employee.name }}</strong>

                <p>{{ employee.email }}</p>

                <p>
                    Employee ID:
                    {{ employee.employee_code or '—' }}
                </p>

            </div>

            {% for error in errors %}

                <p class="account-reset-error">

                    {{ error }}

                </p>

            {% endfor %}


            <form method="post">

                {{ token() }}

                <div class="form-group">

                    <label>New Password *</label>

                    <input

                        type="password"

                        name="new_password"

                        minlength="12"

                        maxlength="128"

                        autocomplete="new-password"

                        required

                    >

                </div>


                <div class="form-group">

                    <label>Confirm New Password *</label>

                    <input

                        type="password"

                        name="confirm_password"

                        minlength="12"

                        maxlength="128"

                        autocomplete="new-password"

                        required

                    >

                </div>


                <label class="account-reset-checkbox">

                    <input

                        type="checkbox"

                        name="force_change"

                        value="1"

                        checked

                    >

                    Require a password change at next login

                </label>


                <div class="account-reset-notice">

                    Resetting this password will invalidate
                    the account's previous password and
                    existing login sessions.

                </div>


                <div class="inline">

                    <button

                        class="btn btn-purple"

                        type="submit"

                    >

                        Reset Password

                    </button>

                    <a

                        class="btn btn-light"

                        href="{{ url_for(
                            'hr_employee_profile',
                            uid=employee.id
                        ) }}"

                    >

                        Cancel

                    </a>

                </div>

            </form>

        </div>

        """,

        employee=employee,

        errors=errors

    )


# --- HR PASSWORD MANAGEMENT (app.py L25583-L25840) ---
@app.route(
    "/hr/password-management",
    methods=["GET", "POST"]
)
@admin_required
def sl_hr_password_reset():

    employees = rows("""

        SELECT id,name,email,designation,department,role

        FROM users

        ORDER BY name

    """)

    selected = request.values.get(
        "uid",
        type=int
    )

    if request.method == "POST":

        employee = row("""

            SELECT id,name

            FROM users

            WHERE id=?

        """, (selected,))

        if not employee:

            flash("Select a valid employee account.", "error")

            return redirect(
                url_for("sl_hr_password_reset")
            )

        password = request.form.get(
            "new_password", ""
        )

        confirm = request.form.get(
            "confirm_password", ""
        )

        error = sl_password_error(password)

        if not error and password != confirm:

            error = "Passwords do not match."

        if error:

            flash(error, "error")

            return redirect(

                url_for(
                    "sl_hr_password_reset",
                    uid=selected
                )

            )

        force_change = int(

            request.form.get(
                "force_change"
            ) == "1"

        )

        connection = db()

        try:

            connection.execute("BEGIN IMMEDIATE")

            connection.execute("""

                UPDATE users

                SET password=?,

                    must_change_password=?

                WHERE id=?

            """, (

                generate_password_hash(password),

                force_change,

                selected

            ))

            connection.execute("""

                INSERT INTO audit_logs

                (user_id,action,created_at)

                VALUES (?,?,?)

            """, (

                g.user["id"],

                f"HR reset password for account #{selected}",

                stamp()

            ))

            connection.commit()

        except Exception:

            connection.rollback()

            raise

        if selected == g.user["id"]:

            session.clear()

            flash("Password updated. Sign in again.")

            return redirect(url_for("login"))

        flash(
            "Password reset successfully. "
            "Share the temporary password securely."
        )

        return redirect(

            url_for(
                "sl_hr_password_reset",
                uid=selected
            )

        )

    return page(

        "Account Password Management",

        """

        <div class="card sl-password-card">

            <h1>Account Password Management</h1>

            <p class="muted">

                HR administrators can reset any account
                without entering the employee's current password.

            </p>

            <form method="post">

                {{ token() }}

                <label>Select Employee *</label>

                <select name="uid" required>

                    <option value="">Select Employee</option>

                    {% for person in employees %}

                        <option
                            value="{{ person.id }}"
                            {{ 'selected'
                               if selected==person.id
                               else '' }}
                        >

                            {{ person.name }}
                            — {{ person.email }}
                            — {{ person.role }}

                        </option>

                    {% endfor %}

                </select>

                <br><br>

                <label>New Password *</label>

                <input
                    type="password"
                    name="new_password"
                    minlength="12"
                    maxlength="128"
                    autocomplete="new-password"
                    required
                >

                <br><br>

                <label>Confirm New Password *</label>

                <input
                    type="password"
                    name="confirm_password"
                    autocomplete="new-password"
                    required
                >

                <label class="sl-include-hr">

                    <input
                        type="checkbox"
                        name="force_change"
                        value="1"
                        checked
                    >

                    Require password change at next login

                </label>

                <p class="muted">

                    Existing login sessions for this account
                    will become invalid after the password reset.

                </p>

                <button class="btn btn-purple">

                    Reset Password

                </button>

            </form>

        </div>

        """,

        employees=employees,

        selected=selected

    )


# --- INDIVIDUAL PERMISSIONS MATRIX PAGE (app.py L40218-L40639) ---
@login_required
def mx_permissions_page():

    if not (
        mx_real_admin()
        or mx_granted("permissions")
    ):
        abort(403)

    actor_id = g.user["id"]

    employees = rows("""

        SELECT id,name,email,designation,
               department,role,status

        FROM users

        WHERE id!=?

        ORDER BY name

    """, (actor_id,))

    selected = request.args.get(
        "employee", type=int
    )


    # =================================================
    # SAVE SELECTED PERMISSIONS
    # =================================================

    if request.method == "POST":

        if not (
            mx_real_admin()
            or mx_granted("permissions", "edit")
        ):
            abort(403)

        expected = session.get("csrf", "")

        supplied = request.form.get("csrf", "")

        if (
            not expected
            or not mx_hmac.compare_digest(
                expected, supplied
            )
        ):
            abort(400)

        selected = request.form.get(
            "user_id", type=int
        )

        if not selected or selected == actor_id:
            abort(403)

        target = row("""
            SELECT *
            FROM users
            WHERE id=?
        """, (selected,))

        if not target:
            abort(404)

        mode = request.form.get(
            "access_mode", "custom"
        )

        if mode not in ("custom", "full"):
            abort(400)

        # Only an actual administrator can promote
        # or demote another full administrator.

        new_role = (
            "Admin" if mode == "full"
            else "Employee"
        )

        if new_role != target["role"]:

            if not mx_real_admin():
                abort(403)

            if request.form.get(
                "confirm_role"
            ) != "1":

                flash(
                    "Confirm the administrator role change.",
                    "error"
                )

                return redirect(url_for(
                    "permissions",
                    employee=selected
                ))

        if (
            mode == "full"
            and target["status"] != "Approved"
        ):

            flash(
                "Activate the employee account first.",
                "error"
            )

            return redirect(url_for(
                "permissions",
                employee=selected
            ))

        if not mx_real_admin():

            mx_protect_account(selected)

        connection = db()

        try:

            connection.execute("BEGIN IMMEDIATE")

            connection.execute("""

                UPDATE users
                SET role=?
                WHERE id=?

            """, (new_role, selected))

            mx_write(

                connection,

                selected,

                "mx:configured",

                (1, 0, 0, 0)

            )

            for key, config in MX_PAGES.items():

                flags = []

                for action in MX_ACTIONS:

                    permitted = True

                    checked = (
                        request.form.get(
                            "mx_" + key + "_" + action
                        ) == "1"
                    )

                    if checked and not mx_real_admin():

                        if not mx_granted(key, action):

                            abort(
                                403,
                                description=(
                                    "You cannot grant a permission "
                                    "that you do not possess."
                                )
                            )

                    flags.append(
                        int(permitted and checked)
                    )

                # View is automatically included
                # whenever another action is granted.

                

                mx_write(

                    connection,

                    selected,

                    MX_PREFIX + key,

                    flags

                )

                company = int(

                    config["company"]

                    and flags[0]

                    and request.form.get(
                        "company_" + key
                    ) == "1"

                )


                if company and not mx_real_admin():

                    if not mx_company(key):

                        abort(
                            403,
                            description=(
                                "You cannot grant company-record "
                                "access that you do not possess."
                            )
                        )



                mx_write(
                    connection,
                    selected,
                    "mx:company:" + key,
                    (company, 0, 0, 0)
                )



                # Keep the original access-control
                # records synchronized.

                if key in PERMISSION_NAMES:

                    mx_write(
                        connection,
                        selected,
                        key,
                        flags
                    )

            connection.execute("""

                INSERT INTO audit_logs (

                    user_id,
                    action,
                    created_at

                )

                VALUES (?,?,?)

            """, (

                actor_id,

                f"Updated individual portal access "
                f"for account #{selected}; role={new_role}",

                stamp()

            ))

            connection.commit()

        except Exception:

            connection.rollback()

            raise

        flash(
            "Employee permissions saved successfully."
        )

        return redirect(url_for(
            "permissions",
            employee=selected
        ))


    # =================================================
    # LOAD EMPLOYEE'S SAVED PERMISSIONS
    # =================================================

    if selected is None and employees:
        selected = employees[0]["id"]

    target = None
    permissions_data = {}

    if selected:

        if selected == actor_id:
            abort(403)

        target = row("""
            SELECT id,name,email,role,status
            FROM users
            WHERE id=?
        """, (selected,))

        if not target:
            abort(404)

        permissions_data = {

            item["module"]: dict(item)

            for item in rows("""

                SELECT *
                FROM access_control
                WHERE user_id=?

            """, (selected,))

        }

    custom_configured = (
        "mx:configured" in permissions_data
    )

    matrix = []

    for key, config in MX_PAGES.items():

        current = permissions_data.get(
            MX_PREFIX + key
        )

        if current is None and not custom_configured:

            current = permissions_data.get(key)

            if key in (
                "create-ticket",
                "ticket-status"
            ):

                current = permissions_data.get(
                    "tickets"
                )

            elif key in (
                "language",
                "theme",
                "date-settings"
            ):

                current = permissions_data.get(
                    "settings"
                )

        if current is None:

            current = {}

            

        matrix.append({

            "key": key,

            "label": config["label"],

            "group": config["group"],

            "actions": config["actions"],

            "company_available": config["company"],

            "company": bool(

                permissions_data.get(
                    "mx:company:" + key, {}
                ).get("can_view")

            ),

            "current": current

        })

    matrix.sort(
        key=lambda item: (
            item["group"],
            item["label"]
        )
    )

    return page(

        "Employee Permissions",

        MX_PERMISSION_TEMPLATE,

        employees=employees,

        target=target,

        matrix_selected=selected,

        matrix=matrix,

        mx_actions=MX_ACTIONS,

        full_access=bool(
            target and target["role"] == "Admin"
        ),

        can_save=(
            mx_real_admin()
            or mx_granted("permissions", "edit")
        ),

        can_promote=mx_real_admin()

    )


# --- INDIVIDUAL PERMISSIONS MATRIX TEMPLATE (app.py L40646) ---
MX_PERMISSION_TEMPLATE = '\n\n<div class="mx-page">\n\n    <h1>Employee Access Permissions</h1>\n\n    <p class="muted">\n\n        Manage individual dashboard pages,\n        record permissions and administrator access.\n\n    </p>\n\n    <div class="card">\n\n        <form method="get">\n\n            <label>Select Employee / Manager</label>\n\n            <select name="employee"\n                    onchange="this.form.submit()">\n\n                {% for person in employees %}\n\n                    <option value="{{ person.id }}"\n                        {{ \'selected\'\n                           if person.id == matrix_selected\n                           else \'\' }}>\n\n                        {{ person.name }}\n                        — {{ person.designation or \'Employee\' }}\n                        — {{ person.role }}\n\n                    </option>\n\n                {% endfor %}\n\n            </select>\n\n        </form>\n\n    </div>\n\n    {% if target %}\n\n    <form method="post" id="mx-form">\n\n        {{ token() }}\n\n        <input type="hidden"\n               name="user_id"\n               value="{{ target.id }}">\n\n        <div class="card">\n\n            <div class="mx-profile">\n\n                <div class="mx-avatar">\n\n                    {{ target.name[:1]|upper }}\n\n                </div>\n\n                <div>\n\n                    <h2>{{ target.name }}</h2>\n\n                    <p class="muted">\n\n                        {{ target.email }}\n\n                    </p>\n\n                </div>\n\n            </div>\n\n            <label>Access Level</label>\n\n            <select name="access_mode" id="mx-mode">\n\n                <option value="custom"\n                    {{ \'selected\'\n                       if not full_access\n                       else \'\' }}>\n\n                    Custom Employee / Manager Access\n\n                </option>\n\n                {% if can_promote or full_access %}\n\n                <option value="full"\n                    {{ \'selected\'\n                       if full_access\n                       else \'\' }}>\n\n                    Full Administrator Access\n\n                </option>\n\n                {% endif %}\n\n            </select>\n\n            <label id="mx-confirm-wrap"\n                   class="mx-confirm"\n                   hidden>\n\n                <input type="checkbox"\n                       name="confirm_role"\n                       value="1"\n                       id="mx-confirm">\n\n                I authorize this administrator role change.\n\n            </label>\n\n        </div>\n\n        <div class="card">\n\n            <div class="mx-toolbar">\n\n                <div>\n\n                    <h2>Module Permission Matrix</h2>\n\n                    <p class="muted">\n\n                        Select the pages and actions this\n                        employee should have.\n\n                    </p>\n\n                </div>\n\n                <div class="mx-buttons">\n\n                    <button type="button"\n                            class="mx-btn secondary"\n                            id="mx-all-view">\n\n                        Allow All Views\n\n                    </button>\n\n                    <button type="button"\n                            class="mx-btn primary"\n                            id="mx-all-grant">\n\n                        Grant All Permissions\n\n                    </button>\n\n                    <button type="button"\n                            class="mx-btn danger"\n                            id="mx-all-revoke">\n\n                        Revoke All\n\n                    </button>\n\n                </div>\n\n            </div>\n\n            <input type="search"\n                   id="mx-search"\n                   placeholder="Search portal modules..."\n                   class="mx-search">\n\n            <p class="muted">\n\n                Company Records grants access to other\n                employees\' records in that module.\n\n                \n    Select each permission individually.\n    View controls dashboard visibility.\n    Create, Edit and Delete selections are saved separately.\n    Operations not yet implemented will remain inactive\n    until their backend functions are added.\n    \n\n            </p>\n\n            <div class="table-wrap mx-table-wrap">\n\n                <table class="mx-table">\n\n                    <thead>\n\n                        <tr>\n\n                            <th>Portal Module</th>\n\n                            <th>View</th>\n\n                            <th>Create</th>\n\n                            <th>Edit</th>\n\n                            <th>Delete</th>\n\n                            <th>Company Records</th>\n\n                        </tr>\n\n                    </thead>\n\n                    <tbody>\n\n                        {% for item in matrix %}\n\n                            {% if loop.first\n                               or loop.previtem.group\n                                  != item.group %}\n\n                            <tr class="mx-group">\n\n                                <td colspan="6">\n\n                                    {{ item.group }}\n\n                                </td>\n\n                            </tr>\n\n                            {% endif %}\n\n                            <tr class="mx-record">\n\n                                <td>\n\n                                    <strong>\n\n                                        {{ item.label }}\n\n                                    </strong>\n\n                                </td>\n\n                                {% for action in mx_actions %}\n\n                                <td>\n\n                                    \n\n<input\n    type="checkbox"\n    name="mx_{{ item.key }}_{{ action }}"\n    value="1"\n    data-action="{{ action }}"\n    aria-label="{{ item.label }} {{ action }}"\n    title="{{ \'Available action\'\n             if action in item.actions\n             else \'Saved preference; action not yet implemented\' }}"\n    {{ \'checked\'\n       if full_access or\n       item.current.get(\'can_\'+action)\n       else \'\' }}\n>\n\n\n\n                                </td>\n\n                                {% endfor %}\n\n                                <td>\n\n                                    {% if item.company_available %}\n\n                                    <input\n                                        type="checkbox"\n                                        name="company_{{ item.key }}"\n                                        value="1"\n                                        data-company="1"\n                                        aria-label="{{ item.label }} company records"\n                                        {{ \'checked\'\n                                           if full_access or item.company\n                                           else \'\' }}\n                                    >\n\n                                    {% else %}\n\n                                        <span class="mx-na">—</span>\n\n                                    {% endif %}\n\n                                </td>\n\n                            </tr>\n\n                        {% endfor %}\n\n                    </tbody>\n\n                </table>\n\n            </div>\n\n            <div id="mx-counter"\n                 class="mx-counter">\n            </div>\n\n            {% if can_save %}\n\n            <div class="mx-footer">\n\n                <button type="submit"\n                        class="mx-btn primary">\n\n                    Save Employee Permissions\n\n                </button>\n\n            </div>\n\n            {% endif %}\n\n        </div>\n\n    </form>\n\n    {% endif %}\n\n</div>\n\n\n<style>\n\n.mx-page {\n\n    width: 100%;\n\n    max-width: 1800px;\n\n    margin: auto;\n\n}\n\n.mx-profile {\n\n    display: flex;\n\n    align-items: center;\n\n    gap: 16px;\n\n    margin-bottom: 22px;\n\n}\n\n.mx-profile h2 {\n\n    margin: 0 0 5px;\n\n}\n\n.mx-avatar {\n\n    width: 54px;\n\n    height: 54px;\n\n    border-radius: 4px;\n\n    display: grid;\n\n    place-items: center;\n\n    background: #E5E5E5;\n\n    color: #2E2E2E;\n\n    font-size: 22px;\n\n    font-weight: 700;\n\n}\n\n.mx-toolbar {\n\n    display: flex;\n\n    justify-content: space-between;\n\n    align-items: center;\n\n    flex-wrap: wrap;\n\n    gap: 15px;\n\n    margin-bottom: 18px;\n\n}\n\n.mx-toolbar h2 {\n\n    margin: 0;\n\n    font-size: 21px;\n\n}\n\n.mx-buttons {\n\n    display: flex;\n\n    flex-wrap: wrap;\n\n    gap: 8px;\n\n}\n\n.mx-btn {\n\n    padding: 12px 17px;\n\n    min-height: 42px;\n\n    border-radius: 4px;\n\n    border: 1px solid transparent;\n\n    cursor: pointer;\n\n    font-size: 13px;\n\n    font-weight: 650;\n\n}\n\n.mx-btn.primary {\n\n    background: #555555;\n\n    color: white;\n\n}\n\n.mx-btn.secondary {\n\n    background: #E5E5E5;\n\n    color: #2E2E2E;\n\n    border-color: #E5E5E5;\n\n}\n\n.mx-btn.danger {\n\n    background: #555555;\n\n    color: white;\n\n}\n\n.mx-btn:hover {\n\n    filter: brightness(1.08);\n\n}\n\n.mx-search {\n\n    width: 100%;\n\n    max-width: 400px;\n\n    margin-bottom: 14px;\n\n}\n\n.mx-table-wrap {\n\n    overflow-x: auto !important;\n\n}\n\nhtml body table.mx-table {\n\n    width: 100% !important;\n\n    min-width: 850px !important;\n\n    table-layout: fixed !important;\n\n    border-collapse: collapse;\n\n}\n\nhtml body .mx-table th {\n\n    background: #E5E5E5 !important;\n\n    color: #2E2E2E !important;\n\n    padding: 16px 12px !important;\n\n    font-size: 12px !important;\n\n    font-weight: 700;\n\n    text-align: center !important;\n\n}\n\nhtml body .mx-table td {\n\n    padding: 13px 12px !important;\n\n    font-size: 13px !important;\n\n    text-align: center !important;\n\n    vertical-align: middle !important;\n\n    border-bottom: 1px solid #E5E5E5;\n\n    height: auto !important;\n\n}\n\nhtml body .mx-table th:first-child,\nhtml body .mx-table td:first-child {\n\n    width: 35%;\n\n    text-align: left !important;\n\n}\n\nhtml body .mx-table th:not(:first-child) {\n\n    width: 13%;\n\n}\n\nhtml body .mx-table .mx-group td {\n\n    background: #E5E5E5 !important;\n\n    color: #2E2E2E !important;\n\n    font-size: 12px !important;\n\n    font-weight: 750;\n\n    padding: 11px 14px !important;\n\n}\n\nhtml body .mx-table .mx-record:nth-child(even) {\n\n    background: #F5F5F5;\n\n}\n\nhtml body .mx-table input[type="checkbox"] {\n\n    width: 20px !important;\n\n    height: 20px !important;\n\n    min-width: 20px !important;\n\n    margin: 0 !important;\n\n    accent-color: #737373;\n\n    cursor: pointer !important;\n\n}\n\n.mx-na {\n\n    color: #A3A3A3;\n\n}\n\n.mx-counter {\n\n    font-size: 12px;\n\n    color: #555555;\n\n    margin: 18px 0;\n\n}\n\n.mx-footer {\n\n    display: flex;\n\n    justify-content: flex-end;\n\n    margin-top: 20px;\n\n}\n\n.mx-confirm {\n\n    display: flex;\n\n    align-items: center;\n\n    gap: 10px;\n\n    margin-top: 18px;\n\n}\n\n.mx-confirm[hidden] {\n\n    display: none !important;\n\n}\n\n.mx-confirm input {\n\n    width: 19px !important;\n\n    height: 19px !important;\n\n}\n\nbody.dark .mx-avatar {\n\n    background: #2E2E2E;\n\n    color: #E5E5E5;\n\n}\n\nbody.dark .mx-btn.secondary {\n\n    background: #2E2E2E;\n\n    color: white;\n\n    border-color: #2E2E2E;\n\n}\n\nhtml body.dark .mx-table th {\n\n    background: #111111 !important;\n\n    color: #E5E5E5 !important;\n\n}\n\nhtml body.dark .mx-table td {\n\n    border-color: #2E2E2E !important;\n\n}\n\nhtml body.dark .mx-table .mx-group td {\n\n    background: #2E2E2E !important;\n\n    color: #E5E5E5 !important;\n\n}\n\nhtml body.dark .mx-table .mx-record:nth-child(even) {\n\n    background: #111111;\n\n}\n\nbody.dark .mx-counter {\n\n    color: #A3A3A3;\n\n}\n\n@media(max-width:700px) {\n\n    .mx-buttons {\n\n        width: 100%;\n\n    }\n\n    .mx-buttons button {\n\n        flex: 1;\n\n        font-size: 11px;\n\n        padding: 10px;\n\n    }\n\n    .mx-footer button {\n\n        width: 100%;\n\n    }\n\n}\n\n</style>\n\n\n<script>\n\n(() => {\n\n    const form = document.getElementById("mx-form");\n\n    if (!form) return;\n\n    const mode = document.getElementById("mx-mode");\n\n    const records = Array.from(\n        form.querySelectorAll(".mx-record")\n    );\n\n    const boxes = Array.from(\n        form.querySelectorAll(".mx-table input[type=checkbox]")\n    );\n\n    const counter = document.getElementById(\n        "mx-counter"\n    );\n\n    const confirmRole = document.getElementById(\n        "mx-confirm"\n    );\n\n    const confirmWrap = document.getElementById(\n        "mx-confirm-wrap"\n    );\n\n    const wasAdmin =\n        {{ \'true\' if full_access else \'false\' }};\n\n    function refresh() {\n\n        const selected = boxes.filter(\n            box => box.checked\n        ).length;\n\n        const pages = records.filter(row =>\n            row.querySelector(\n                \'[data-action="view"]\'\n            )?.checked\n        ).length;\n\n        counter.textContent =\n\n            pages + " dashboard pages selected — "\n\n            + selected + " of " + boxes.length\n\n            + " available permissions selected";\n\n        const changed =\n\n            (mode.value === "full") !== wasAdmin;\n\n        confirmWrap.hidden = !changed;\n\n        confirmRole.required = changed;\n\n        if (!changed) {\n\n            confirmRole.checked = false;\n\n        }\n\n    }\n\n\n    // Allow all pages to be viewed.\n\n    document.getElementById(\n        "mx-all-view"\n    ).addEventListener("click", () => {\n\n        mode.value = "custom";\n\n        boxes.forEach(box => {\n\n            if (box.dataset.action === "view") {\n\n                box.checked = true;\n\n            }\n\n        });\n\n        refresh();\n\n    });\n\n\n    // Grant all available custom permissions.\n    // Does not automatically promote the employee.\n\n    document.getElementById(\n        "mx-all-grant"\n    ).addEventListener("click", () => {\n\n        mode.value = "custom";\n\n        boxes.forEach(box => {\n\n            box.checked = true;\n\n        });\n\n        refresh();\n\n    });\n\n\n    // Clear all selected permissions.\n\n    document.getElementById(\n        "mx-all-revoke"\n    ).addEventListener("click", () => {\n\n        mode.value = "custom";\n\n        boxes.forEach(box => {\n\n            box.checked = false;\n\n        });\n\n        refresh();\n\n    });\n\n\n    // Full administrator is a separate choice.\n\n    mode.addEventListener("change", () => {\n\n        if (mode.value === "full") {\n\n            boxes.forEach(box => {\n\n                box.checked = true;\n\n            });\n\n        }\n\n        refresh();\n\n    });\n\n\n    // All existing actions remain selectable.\n\n    boxes.forEach(box => {\n\n        box.addEventListener("change", () => {\n\n            const row = box.closest("tr");\n\n            const view = row.querySelector(\n                \'[data-action="view"]\'\n            );\n\n            \n\n            \n\n            if (mode.value === "full") {\n\n                mode.value = "custom";\n\n            }\n\n            refresh();\n\n        });\n\n    });\n\n\n    // Search individual portal pages.\n\n    document.getElementById(\n        "mx-search"\n    ).addEventListener("input", event => {\n\n        const query = event.target.value\n\n            .toLowerCase()\n\n            .trim();\n\n        records.forEach(row => {\n\n            row.hidden = !row.textContent\n\n                .toLowerCase()\n\n                .includes(query);\n\n        });\n\n    });\n\n    refresh();\n\n})();\n\n</script>\n\n\n\n<style>\n\n/* STAR LINK MANUAL PERMISSION SELECTION V8 */\n\nhtml body .mx-table input[type="checkbox"] {\n\n    appearance: auto !important;\n\n    -webkit-appearance: auto !important;\n\n    width: 22px !important;\n\n    height: 22px !important;\n\n    min-width: 22px !important;\n\n    accent-color: #737373 !important;\n\n    opacity: 1 !important;\n\n    cursor: pointer !important;\n\n    margin: 0 !important;\n\n}\n\nhtml body .mx-table td {\n\n    text-align: center !important;\n\n    vertical-align: middle !important;\n\n    padding: 13px 15px !important;\n\n}\n\nhtml body .mx-table td:first-child {\n\n    text-align: left !important;\n\n    font-weight: 600;\n\n}\n\nhtml body .mx-table th {\n\n    text-align: center !important;\n\n    white-space: nowrap !important;\n\n}\n\nhtml body .mx-table th:first-child {\n\n    text-align: left !important;\n\n}\n\nhtml body .mx-table .mx-record:hover {\n\n    background: #E5E5E5 !important;\n\n}\n\nhtml body.dark .mx-table .mx-record:hover {\n\n    background: #2E2E2E !important;\n\n}\n\nhtml body .mx-table .mx-group td {\n\n    font-size: 12px !important;\n\n    letter-spacing: .4px;\n\n    text-transform: uppercase;\n\n}\n\n</style>\n\n'
