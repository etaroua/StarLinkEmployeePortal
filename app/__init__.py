import os
from datetime import timedelta

from flask import Flask, g, request

from config import SECRET

app = Flask(__name__)

app.config.update(
    SECRET_KEY=SECRET,
    MAX_CONTENT_LENGTH=16 * 1024 * 1024,
    MAX_FORM_MEMORY_SIZE=2_100_000,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1" or os.getenv("RENDER") == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8)
)

# 1. Database + nt3_current_actor SQLite function wrapper (app.py L58132-L58152)
#    Installed BEFORE any other module imports `db` so triggers always see it.
from app.core import database as _database

_nt3_previous_db = _database.db


def _nt3_current_actor():
    user = g.get("user")
    return user["id"] if user else None


def _nt3_db():
    connection = _nt3_previous_db()
    connection.create_function(
        "nt3_current_actor",
        0,
        _nt3_current_actor
    )
    return connection


_database.db = _nt3_db

# 2. Core modules & hooks
from app.core import modules as _modules
from app.core import utils as _utils
from app.core import security as _security
from app.core import permissions as _permissions
from app.core import exceptions as _exceptions
from app.core import ui as _ui

MODULES = _modules.MODULES
if "Rejected" not in MODULES["support"]["statuses"]:
    MODULES["support"]["statuses"].append("Rejected")  # app.py L9132-L9134

# Re-export for run.py (`from app import app, reset_admin_password`)
reset_admin_password = _security.reset_admin_password

# 3. Register all core route modules
from app.routes import (
    access_admin,
    admin as admin_routes,
    announcements,
    approvals,
    attendance,
    auth,
    calendar,
    dashboard,
    documents,
    employees,
    generic_modules,
    hr_profiles,
    leaves,
    notifications,
    profile,
    reports,
    tasks,
    tickets,
    timeline,
    work_completion,
    workflows,
)

# 4. Hooks & legacy URL aliases (exact before_request order matching app.py:
#    load_user -> required_profile_gate -> mandatory_onboarding (wrapped per L12713-L12750)
#    -> sl_validate_new_passwords -> mx_authorize_page)
from app.core import hooks as _hooks

_existing_onboarding = _hooks.mandatory_onboarding


def _onboarding_after_profile():
    if request.endpoint != "profile_details":
        return _existing_onboarding()


app.before_request_funcs[None] = [
    _security.load_user,
    _hooks.required_profile_gate,
    _onboarding_after_profile,
    _security.sl_validate_new_passwords,
    _hooks.mx_authorize_page,
]

# 5. View-function overrides from extracted modules
app.view_functions["permissions"] = access_admin.mx_permissions_page  # app.py L40653
app.view_functions["sl_fix_notifications"] = notifications.nc2_centre  # app.py L57597
if "nc2_live" in app.view_functions:
    app.view_functions["nc2_live"] = notifications.nt3_bell_feed  # app.py L58642

# 6. Populate & filter MX_PAGES in place (app.py L39036-L39396)
from app.services.permission_service import MX_ACTIONS, MX_PAGES, mx_add

for mx_module, mx_config in MODULES.items():

    mx_label = {
        "tasks": "My Tasks",
        "tickets": "All Tickets",
        "leaves": "Vacations",
        "team-calendar": "Team Calendar Records"
    }.get(mx_module, mx_config["title"])

    mx_add(
        mx_module,
        mx_label,
        "module_page",
        mx_config.get("icon", "file"),
        mx_config.get("color", "purple"),
        MX_ACTIONS,
        module=mx_module,
        company=True,
        group="Record Management"
    )


# =====================================================
# PERSONAL WORKSPACE
# =====================================================

mx_add(
    "profile",
    "My Profile",
    "profile",
    "user",
    "pink",
    ("view", "edit")
)

mx_add(
    "settings",
    "Personal Settings",
    "preferences",
    "settings",
    "purple",
    ("view", "edit")
)

mx_add(
    "language",
    "Language",
    "preferences",
    "settings",
    "purple",
    ("view", "edit")
)

mx_add(
    "theme",
    "Theme Settings",
    "preferences",
    "settings",
    "purple",
    ("view", "edit")
)

mx_add(
    "date-settings",
    "Time & Date",
    "preferences",
    "clock",
    "purple",
    ("view", "edit")
)

mx_add(
    "password",
    "Change My Password",
    "password_settings",
    "lock"
)

mx_add(
    "announcements",
    "Communication",
    "communication",
    "mail",
    "red",
    MX_ACTIONS
)

mx_add(
    "vacation-calendar",
    "Vacation Calendar",
    "slcr_vacation_calendar",
    "calendar",
    "green",
    company=True
)

mx_add(
    "timeline",
    "Employee Timeline",
    "timeline",
    "clock"
)

mx_add(
    "scores",
    "Score Breakdown",
    "scores",
    "target",
    "red"
)

mx_add(
    "work-hours",
    "Work Hours",
    "work_hours",
    "clock",
    "teal",
    company=True
)

mx_add(
    "task-performance",
    "Task Performance",
    "task_performance",
    "file",
    "teal"
)

mx_add(
    "my-requests",
    "My Requests",
    "my_workflow_requests",
    "check",
    "green"
)

mx_add(
    "approval-inbox",
    "Approval Inbox",
    "team_approvals",
    "check",
    "green",
    ("view", "edit")
)

mx_add(
    "notifications",
    "Notifications",
    "sl_fix_notifications",
    "mail"
)


# =====================================================
# SEPARATE TICKETING PAGES
# =====================================================

mx_add(
    "create-ticket",
    "Create Ticket",
    "create_ticket",
    "ticket",
    "pink",
    ("view", "create"),
    group="Ticketing System"
)

mx_add(
    "ticket-status",
    "Ticket Status",
    "ticket_status",
    "alert",
    "pink",
    group="Ticketing System"
)

mx_add(
    "ticket-approvals",
    "Ticket Approvals",
    "ticket_approvals",
    "check",
    "green",
    ("view", "edit"),
    administrative=True,
    group="Ticketing System"
)


# =====================================================
# SEPARATE ADMINISTRATIVE PAGES
# =====================================================

MX_ADMIN_PAGES = [

    (
        "add-employee",
        "Add Employee",
        "add_employee",
        "add-user",
        "green",
        ("view", "create")
    ),

    (
        "workforce",
        "Workforce Management",
        "workforce",
        "users",
        "pink",
        ("view", "edit")
    ),

    (
        "permissions",
        "Employee Permissions",
        "permissions",
        "lock",
        "purple",
        ("view", "edit")
    ),

    (
        "approvals",
        "Approvals",
        "approvals",
        "check",
        "green",
        ("view", "edit")
    ),

    (
        "approval-history",
        "Approval History",
        "approval_history",
        "clock",
        "purple",
        ("view",)
    ),

    (
        "approved-requests",
        "Approved Requests",
        "approved",
        "check",
        "green",
        ("view",)
    ),

    (
        "roles",
        "Roles",
        "roles",
        "users",
        "purple",
        ("view", "create", "edit")
    ),

    (
        "analytics",
        "Analytics",
        "analytics",
        "chart",
        "red",
        ("view",)
    ),

    (
        "reports",
        "Reports",
        "reports",
        "file",
        "teal",
        ("view",)
    ),

    (
        "company-calendar",
        "Team Calendar",
        "calendar_page",
        "calendar",
        "teal",
        ("view",)
    ),

    (
        "departments",
        "Departments",
        "departments",
        "building",
        "teal",
        ("view", "create")
    ),

    (
        "audit-trail",
        "Audit Trail",
        "audit_trail",
        "file",
        "teal",
        ("view",)
    ),

    (
        "workflow",
        "Workflow Configuration",
        "workflow_settings",
        "settings",
        "purple",
        ("view", "edit")
    ),

    (
        "employee-profiles",
        "Employee Profiles",
        "hr_employee_profiles",
        "users",
        "purple",
        ("view", "edit")
    ),

    (
        "eligible-approvers",
        "Manage Eligible Approvers",
        "sl_manage_approvers",
        "users",
        "purple",
        ("view", "edit")
    ),

    (
        "reset-password",
        "Reset Account Password",
        "sl_hr_password_reset",
        "lock",
        "purple",
        ("view", "edit")
    )

]

for key, label, endpoint, icon_name, color, actions in MX_ADMIN_PAGES:

    mx_add(
        key,
        label,
        endpoint,
        icon_name,
        color,
        actions,
        administrative=True,
        group="Administration"
    )


_mx_filtered = {
    key: config
    for key, config in MX_PAGES.items()
    if config["endpoint"] in app.view_functions
}
MX_PAGES.clear()
MX_PAGES.update(_mx_filtered)

# 7. Register Jinja template globals provided by extracted modules
from app.models.employee_record import can_modify
from app.repositories.user_repository import sen_employee_list
from app.services.approval_service import (
    SL_APPROVAL_MODULES,
    WORKFLOW_MODULES,
    approval_stage,
    sl_all_approval_people,
    sl_default_chain,
    sl_form_approvers,
    sl_optional_stages,
    sl_required_reviewers,
)
from app.services.work_completion import (
    sl_wc_can_change,
    sl_wc_created,
    sl_wc_format,
    sl_wc_load,
)
from app.services.attendance_service import fh_attendance_hours
from app.services.employee_service import profile_required, sen_can_choose
from app.services.notification_service import nt3_description


# Header profile photo helper (app.py L13951-L13976)
def header_photo_available():

    if not g.user:
        return False

    if g.user["must_change_password"]:
        return False

    if profile_required(g.user):
        return False

    photograph = _database.row(
        """
        SELECT user_id
        FROM profile_photos
        WHERE user_id=?
        """,
        (g.user["id"],)
    )

    return photograph is not None


app.jinja_env.globals.update(
    csrf=_security.csrf,
    admin=_permissions.admin,
    allowed=_permissions.allowed,
    supported_actions=_permissions.supported_actions,
    can_modify=can_modify,
    workflow_modules=WORKFLOW_MODULES,
    active_request_states=workflows.ACTIVE_REQUEST_STATES,
    approval_stage=approval_stage,
    sl_approval_modules=SL_APPROVAL_MODULES,
    sl_form_approvers=sl_form_approvers,
    sl_required_reviewers=sl_required_reviewers,
    sl_default_chain=sl_default_chain,
    sl_countries=hr_profiles.SL_COUNTRIES,
    sl_uae_notification_time=_utils.sl_uae_notification_time,
    fh_attendance_hours=fh_attendance_hours,
    sen_can_choose=sen_can_choose,
    sen_employee_list=sen_employee_list,
    nt3_description=nt3_description,
    header_photo_available=header_photo_available,
    sl_all_approval_people=sl_all_approval_people,
    sl_optional_stages=sl_optional_stages,
    sl_wc_format=sl_wc_format,
    sl_wc_created=sl_wc_created,
    sl_wc_load=sl_wc_load,
    sl_wc_can_change=sl_wc_can_change,
)

# 8. Initialize database schema & seed HR Admin account (app.py L73882-L73883)
from app.core.database_init import init_db, sl_wc_enabled

app.jinja_env.globals["sl_wc_enabled"] = sl_wc_enabled

with app.app_context():
    init_db()
