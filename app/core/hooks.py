from urllib.parse import urlsplit as flf_urlsplit

from flask import abort, g, redirect, request, session, url_for

from app import app
from app.core.decorators import login_required
from app.core.modules import MODULES
from app.core.permissions import admin, allowed, require
from app.services.auth_service import flf_login_destination, mx_protect_account
from app.services.employee_service import profile_required
from app.services.permission_service import (
    MX_PAGES,
    mx_company,
    mx_configured,
    mx_granted,
    mx_real_admin,
)

# Already extracted elsewhere (no duplication):
# - close_db (app.py L143-L148) -> app/core/database.py
# - load_user (app.py L791-L841) -> app/core/security.py
# - security_headers (app.py L8719-L8731) -> app/core/security.py
# - sl_validate_new_passwords (app.py L25504-L25576) -> app/core/security.py
#
# NOTE: Final app/__init__.py must preserve exact before_request execution order:
#   load_user -> required_profile_gate -> mandatory_onboarding (wrapped per L12713-L12750)
#   -> sl_validate_new_passwords -> mx_authorize_page
# Also apply the L35016-L35030 hook ordering patch if using the SLP profile flow.


# --- PREVIOUS ROUTE COMPATIBILITY ALIASES (app.py L8614-L8646) ---
ALIASES = {
    "/documents": "documents",
    "/attendance": "attendance",
    "/tasks": "tasks",
    "/leaves": "leaves",
    "/support": "support",
    "/Timesheets": "timesheets",
    "/ExtraWork": "extra-work",
    "/Onboarding": "onboarding",
    "/PerformanceManagement": "performance",
    "/Transportation": "transportation"
}


def make_alias(module):

    @login_required
    def alias():

        require(module)

        return redirect(url_for("module_page", module=module))

    return alias


for index, (path, module) in enumerate(ALIASES.items()):

    app.add_url_rule(
        path,
        endpoint=f"legacy_module_{index}",
        view_func=make_alias(module)
    )


# --- MANDATORY ONBOARDING GATE (app.py L9226-L9271) ---
@app.before_request
def mandatory_onboarding():

    if not g.user:

        return

    # HR is exempt from employee onboarding.

    if admin():

        return

    # Temporary passwords must be changed first.

    if g.user["must_change_password"]:

        return

    if g.user["onboarded_at"]:

        return

    allowed_endpoints = {

        "first_onboarding",

        "profile_picture",

        "password_settings",

        "logout",

        "static"

    }

    if request.endpoint in allowed_endpoints:

        return

    return redirect(

        url_for("first_onboarding")

    )


# --- REQUIRED PROFILE GATE (app.py L12638-L12706) ---
@app.before_request


def required_profile_gate():

    if not g.user:

        return

    # Temporary password change comes first.

    if g.user["must_change_password"]:

        return

    # Allow users to log out or change their passwords.

    if request.endpoint in (

        "logout",

        "password_settings",

        "static"

    ):

        return

    incomplete = profile_required(g.user)

    # Allow users with completed profiles to access
    # their permitted workspace normally.

    if not incomplete:

        session.pop(
            "_sl_profile_form_opened",
            None
        )

        session.pop(
            "_sl_profile_navigation_warning",
            None
        )

        return

    # Open the mandatory form without a warning
    # during the initial login.

    if request.endpoint == "profile_details":

        session["_sl_profile_form_opened"] = True

        return

    # Prevent navigation to another portal page.
    # Only show the warning after the form was opened.

    if session.get("_sl_profile_form_opened"):

        session["_sl_profile_navigation_warning"] = True

    return redirect(

        url_for("profile_details")

    )


# --- FIRST-LOGIN REDIRECT FLOW (app.py L36045-L36158) ---
@app.after_request
def flf_redirect_flow(response):

    user = getattr(g, "user", None)

    if not user:

        return response

    if session.get("user_id") != user["id"]:

        return response

    if user["status"] != "Approved":

        return response

    if response.status_code not in (302, 303):

        return response

    location = response.headers.get("Location", "")

    destination = flf_urlsplit(location).path

    endpoint = request.endpoint

    dashboard_url = url_for("dashboard")

    profile_url = url_for("profile")

    details_url = url_for("profile_details")


    # =================================================
    # LOGIN AND SIGNUP
    # =================================================

    if endpoint in ("login", "signup"):

        known_destinations = {

            dashboard_url,

            profile_url,

            details_url

        }

        if "first_onboarding" in app.view_functions:

            known_destinations.add(
                url_for("first_onboarding")
            )

        if "password_settings" in app.view_functions:

            known_destinations.add(
                url_for("password_settings")
            )

        if destination in known_destinations:

            response.headers["Location"] = (
                flf_login_destination(user)
            )

        return response


    # =================================================
    # AFTER SAVING ALL PROFILE INFORMATION
    # =================================================

    if (
        endpoint == "profile_details"
        and request.method == "POST"
    ):

        if destination == dashboard_url:

            response.headers["Location"] = profile_url

        return response


    # =================================================
    # AFTER COMPLETING DOCUMENT ONBOARDING
    # =================================================

    if endpoint == "first_onboarding":

        if destination == dashboard_url:

            response.headers["Location"] = profile_url

        return response


    # =================================================
    # OPENING THE WEBSITE WHILE ALREADY LOGGED IN
    # =================================================

    if (
        request.path == "/"
        and destination == dashboard_url
    ):

        response.headers["Location"] = (
            flf_login_destination(user)
        )

    return response


# --- INDIVIDUAL PORTAL PAGE AUTHORIZATION (app.py L39687-L40018) ---
@app.before_request
def mx_authorize_page():

    g.mx_page_authority = False

    if not g.user or mx_real_admin():
        return

    if not mx_configured():
        return

    endpoint = request.endpoint

    args = request.view_args or {}

    method = request.method

    # Keep existing mandatory onboarding,
    # password changes and logout available.

    if endpoint in (
        "login",
        "signup",
        "logout",
        "profile",
        "profile_details",
        "password_settings",
        "first_onboarding",
        "dashboard",
        "static"
    ):
        return


    # =================================================
    # GENERIC RECORD PAGES
    # =================================================

    module_actions = {

        "module_page":
            "create" if method == "POST" else "view",

        "edit_record": "edit",

        "delete_record": "delete",

        "sl_wc_change": "edit",

        "sl_change_work_status": "edit"

    }

    module = args.get("module")

    if endpoint in module_actions:

        if module not in MODULES:
            abort(404)

        action = module_actions[endpoint]

        if not allowed(module, action):
            abort(403)

        if (
            mx_company(module)
            or MODULES[module].get("hr_only")
            or (
                module == "tickets"
                and endpoint == "module_page"
                and method == "GET"
                and request.args.get("status") == "Open"
                and mx_granted("ticket-approvals")
            )
        ):

            g.mx_page_authority = True

        return


    # =================================================
    # ATTENDANCE AND PRIVATE DOCUMENTS
    # =================================================

    if endpoint in (
        "attendance_camera_challenge",
        "mark_attendance"
    ):

        if not allowed("attendance", "create"):
            abort(403)

        # Preserve camera-only attendance.
        return

    if endpoint == "attendance_photo":

        if not allowed("attendance"):
            abort(403)

        g.mx_page_authority = mx_company(
            "attendance"
        )

        return

    if endpoint == "download_document":

        if not allowed("documents"):
            abort(403)

        g.mx_page_authority = mx_company(
            "documents"
        )

        return

    if endpoint in (
        "profile_picture",
        "identity_document_copy"
    ):

        # The original route still enforces ownership
        # unless employee-profile access was delegated.

        if mx_granted("employee-profiles"):
            g.mx_page_authority = True

        return


    # =================================================
    # APPROVAL AND REVIEW ACTIONS
    # =================================================

    if endpoint == "review_record":

        permitted = mx_granted(
            "approvals",
            "edit" if method == "POST" else "view"
        )

        if module == "tickets":

            permitted = permitted or mx_granted(
                "ticket-approvals",
                "edit" if method == "POST" else "view"
            )

        if not permitted:
            abort(403)

        g.mx_page_authority = True

        return

    if endpoint == "delegated_decision":

        if not mx_granted(
            "approval-inbox", "edit"
        ):
            abort(403)

        # Existing assigned-reviewer checks remain.
        return


    # =================================================
    # ADMINISTRATIVE SUB-PAGES
    # =================================================

    subpages = {

        "employee_edit":
            ("workforce", "edit"),

        "employee_status":
            ("workforce", "edit"),

        "employee_reset_password":
            ("reset-password", "edit"),

        "hr_reset_account_password":
            ("reset-password", "edit"),

        "hr_employee_profile":
            ("employee-profiles", "view"),

        "hr_edit_employee_profile":
            ("employee-profiles", "edit"),

        "download_report":
            ("reports", "view"),

        "edit_announcement":
            ("announcements", "edit"),

        "delete_announcement":
            ("announcements", "delete")

    }

    if endpoint in subpages:

        key, action = subpages[endpoint]

        if not mx_granted(key, action):
            abort(403)

        if (
            method == "POST"
            and endpoint in (
                "employee_edit",
                "employee_status",
                "employee_reset_password",
                "hr_reset_account_password",
                "hr_edit_employee_profile"
            )
        ):

            mx_protect_account(
                args.get("uid")
                or args.get("user_id")
            )

        g.mx_page_authority = True

        return


    # =================================================
    # PERSONAL SETTINGS
    # =================================================

    if endpoint == "preferences":

        action = (
            "edit" if method == "POST"
            else "view"
        )

        if not allowed("settings", action):
            abort(403)

        return


    # =================================================
    # INDEPENDENT MAIN DASHBOARD PAGES
    # =================================================

    matches = [

        (key, config)

        for key, config in MX_PAGES.items()

        if config["endpoint"] == endpoint

        and endpoint != "module_page"

    ]

    if not matches:
        return

    selected = None

    for key, config in matches:

        if not mx_granted(key):
            continue

        action = "view"

        if endpoint == "create_ticket":
            action = "create"

        elif method == "POST":

            if key in (
                "add-employee",
                "departments",
                "announcements"
            ):

                action = "create"

            elif key == "roles":

                action = (
                    "create"
                    if request.form.get("action") == "create"
                    else "edit"
                )

            else:

                action = "edit"

        if mx_granted(key, action):

            selected = (key, config)

            break

    if not selected:
        abort(403)

    key, config = selected

    if (
        endpoint == "sl_hr_password_reset"
        and method == "POST"
    ):

        mx_protect_account(
            request.values.get("uid", type=int)
        )

    if (
        config["administrative"]
        or mx_company(key)
        or (
            key == "announcements"
            and method == "POST"
        )
    ):

        g.mx_page_authority = True
