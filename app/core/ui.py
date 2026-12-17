from flask import g, render_template_string, url_for

from config import LOGO
from app.core.database import row
from app.core.modules import MODULES
from app.core.permissions import admin, allowed
from app.core.utils import today

# NOTE: app.jinja_env.globals.update(csrf=csrf, admin=admin, allowed=allowed,
# supported_actions=supported_actions) at app.py L1390-L1395 belongs in final app/__init__.py wiring.
# NOTE: Base definitions extracted verbatim; later stacked overrides remain separate:
# - visible_menu (11x total across app.py)
# - dashboard_tiles (5x total across app.py)
# - LAYOUT (58x assignments/injections across app.py)
# - page (18x total across app.py, last at L50562)


# --- ICONS, NAVIGATION MENU & USER PREFERENCES (app.py L947-L1387) ---
ICONS = {

    "file": """
        <path d="M25 8h38l20 20v64H25z" fill="currentColor"/>
        <path d="M63 8v22h20" fill="white" opacity=".5"/>
        <path d="M37 44h32M37 57h32M37 70h23"
        stroke="white" stroke-width="5" stroke-linecap="round"/>
    """,

    "tasks": """
        <rect x="22" y="15" width="60" height="78"
        rx="6" fill="currentColor"/>
        <rect x="36" y="5" width="32" height="20"
        rx="5" fill="currentColor"/>
        <path d="M31 42l7 7 13-15M31 67l7 7 13-15"
        stroke="white" stroke-width="5" fill="none"/>
        <path d="M56 43h15M56 68h15"
        stroke="white" stroke-width="5"/>
    """,

    "clock": """
        <circle cx="50" cy="50" r="44" fill="currentColor"/>
        <circle cx="50" cy="50" r="33" fill="white"/>
        <path d="M50 25v27l20 12"
        stroke="currentColor" stroke-width="7"
        fill="none" stroke-linecap="round"/>
    """,

    "users": """
        <circle cx="50" cy="24" r="19" fill="currentColor"/>
        <circle cx="17" cy="31" r="14"
        fill="currentColor" opacity=".55"/>
        <circle cx="83" cy="31" r="14"
        fill="currentColor" opacity=".55"/>
        <path d="M28 94V61a22 22 0 0 1 44 0v33z"
        fill="currentColor"/>
        <path d="M2 90V61a16 16 0 0 1 21-15v44z
        M77 90V46a16 16 0 0 1 21 15v29z"
        fill="currentColor" opacity=".6"/>
    """,

    "user": """
        <circle cx="50" cy="28" r="23" fill="currentColor"/>
        <path d="M10 94V80a40 40 0 0 1 80 0v14z"
        fill="currentColor"/>
    """,

    "add-user": """
        <circle cx="38" cy="24" r="19" fill="currentColor"/>
        <path d="M5 94V75a33 33 0 0 1 66 0v19z"
        fill="currentColor"/>
        <path d="M82 23v34M65 40h34"
        stroke="currentColor" stroke-width="9"
        stroke-linecap="round"/>
    """,

    "mail": """
        <rect x="6" y="18" width="88" height="65"
        rx="2" fill="currentColor"/>
        <path d="M6 22L50 54 94 22"
        fill="none" stroke="white" stroke-width="5"/>
    """,

    "alert": """
        <path d="M43 12q7-12 14 0l38 66
        q7 12-7 12H12q-14 0-7-12z"
        fill="currentColor"/>
        <path d="M44 31h12l-3 30h-6z" fill="white"/>
        <circle cx="50" cy="74" r="6" fill="white"/>
    """,

    "chart": """
        <rect x="8" y="57" width="16" height="30"
        fill="currentColor" opacity=".5"/>
        <rect x="30" y="42" width="16" height="45"
        fill="currentColor" opacity=".7"/>
        <rect x="52" y="25" width="16" height="62"
        fill="currentColor"/>
        <rect x="74" y="9" width="16" height="78"
        fill="currentColor" opacity=".8"/>
        <rect x="7" y="91" width="84" height="6"
        fill="currentColor"/>
    """,

    "calendar": """
        <rect x="9" y="15" width="82" height="77"
        rx="6" fill="currentColor"/>
        <rect x="18" y="37" width="64" height="47"
        fill="white"/>
        <path d="M28 7v19M72 7v19"
        stroke="currentColor" stroke-width="9"
        stroke-linecap="round"/>
        <path d="M30 60l13 13 27-26"
        stroke="currentColor" stroke-width="8" fill="none"/>
    """,

    "support": """
        <circle cx="55" cy="18" r="15" fill="currentColor"/>
        <circle cx="28" cy="34" r="12"
        fill="currentColor" opacity=".6"/>
        <path d="M36 66V49a20 20 0 0 1 40 0v20z"
        fill="currentColor"/>
        <path d="M14 65l18 12 28-4 14-15q9-7 15 1
        L64 91H31L5 73z" fill="currentColor" opacity=".6"/>
    """,

    "ticket": """
        <path d="M8 20h84v21a10 10 0 0 0 0 20v20H8V61
        a10 10 0 0 0 0-20z" fill="currentColor"/>
        <path d="M68 24v9M68 40v9M68 56v9M68 72v6"
        stroke="white" stroke-width="4"/>
        <path d="M23 43h30M23 56h25"
        stroke="white" stroke-width="5"/>
    """,

    "lock": """
        <path d="M28 45V28a22 22 0 0 1 44 0v17"
        fill="none" stroke="currentColor" stroke-width="12"/>
        <rect x="13" y="40" width="74" height="54"
        rx="8" fill="currentColor"/>
        <circle cx="50" cy="60" r="8" fill="white"/>
        <path d="M46 63h8v17h-8z" fill="white"/>
    """,

    "building": """
        <rect x="17" y="7" width="66" height="87"
        rx="3" fill="currentColor"/>
        <path d="M28 20h13v13H28zM59 20h13v13H59z
        M28 42h13v13H28zM59 42h13v13H59z
        M28 64h13v13H28zM59 64h13v13H59z
        M43 76h14v18H43z" fill="white"/>
    """,

    "graduation": """
        <path d="M2 35L50 12 98 35 50 58z" fill="currentColor"/>
        <path d="M24 50v25q26 20 52 0V50"
        fill="currentColor" opacity=".8"/>
        <path d="M86 40v38" stroke="currentColor" stroke-width="5"/>
        <circle cx="86" cy="82" r="5" fill="currentColor"/>
    """,

    "box": """
        <path d="M8 25L50 6 92 25v49L50 94 8 74z"
        fill="currentColor"/>
        <path d="M8 25l42 22 42-22M50 47v47"
        stroke="white" stroke-width="4" fill="none"/>
    """,

    "target": """
        <circle cx="50" cy="50" r="44" fill="currentColor"/>
        <circle cx="50" cy="50" r="32" fill="white"/>
        <circle cx="50" cy="50" r="22" fill="currentColor"/>
        <circle cx="50" cy="50" r="11" fill="white"/>
        <circle cx="50" cy="50" r="5" fill="currentColor"/>
    """,

    "star": """
        <path d="M50 4l14 30 33 5-24 24
        6 33-29-16-29 16 6-33L3 39l33-5z"
        fill="currentColor"/>
    """,

    "phone": """
        <path d="M17 6h22l11 26-16 10q9 20 29 29
        l10-16 24 10v23q-8 21-35 4C19 69-8 27 17 6z"
        fill="currentColor"/>
    """,

    "bus": """
        <rect x="10" y="6" width="80" height="79"
        rx="12" fill="currentColor"/>
        <rect x="18" y="20" width="64" height="33"
        rx="4" fill="white"/>
        <path d="M21 85v12M79 85v12"
        stroke="currentColor" stroke-width="12"/>
        <circle cx="25" cy="70" r="7" fill="white"/>
        <circle cx="75" cy="70" r="7" fill="white"/>
    """,

    "check": """
        <circle cx="50" cy="50" r="44" fill="currentColor"/>
        <path d="M25 50l17 18 34-37" fill="none"
        stroke="white" stroke-width="10"
        stroke-linecap="round" stroke-linejoin="round"/>
    """,

    "settings": """
        <g fill="currentColor">
        <circle cx="50" cy="50" r="34"/>
        <rect x="40" y="2" width="20" height="96" rx="4"/>
        <rect x="2" y="40" width="96" height="20" rx="4"/>
        <rect x="40" y="2" width="20" height="96"
        transform="rotate(45 50 50)"/>
        <rect x="40" y="2" width="20" height="96"
        transform="rotate(-45 50 50)"/>
        </g>
        <circle cx="50" cy="50" r="17" fill="white"/>
    """
}


# =========================================================
# NAVIGATION MENU
# =========================================================

GROUPS = [

    ("My Portal", [
        ("Onboarding", "module_page", "onboarding"),
        ("My Tasks", "module_page", "tasks"),
        ("Timesheets", "module_page", "timesheets"),
        ("Internal Support", "module_page", "support"),
        ("Vacations", "module_page", "leaves"),
        ("Extra Work", "module_page", "extra-work"),
        ("Profile", "profile", "profile"),
        ("Language", "preferences", "settings")
    ], False),

    ("Admin Portal", [
        ("Add Employee", "add_employee", ""),
        ("Workforce Management", "workforce", ""),
        ("Approvals", "approvals", ""),
        ("Approval History", "approval_history", ""),
        ("Approved Requests", "approved", ""),
        ("Tasks", "module_page", "tasks"),
        ("Assets", "module_page", "assets"),
        ("Roles", "roles", ""),
        ("KPI", "module_page", "kpi"),
        ("Analytics", "analytics", ""),
        ("Onboarding", "module_page", "onboarding"),
        ("Reports", "reports", ""),
        ("Team Calendar", "calendar_page", "")
    ], True),

    ("Permissions", [
        ("Employee Permissions", "permissions", "")
    ], True),

    ("Departments", [
        ("Departments", "departments", "")
    ], True),

    ("Ticketing System", [
        ("Create Ticket", "create_ticket", "tickets"),
        ("All Tickets", "module_page", "tickets"),
        ("Ticket Status", "ticket_status", "tickets")
    ], False),

    ("HR Ticket Administration", [
        ("Ticket Approvals", "ticket_approvals", ""),
        ("Audit Trail", "audit_trail", "")
    ], True),

    ("Dashboards", [
        ("Performance", "module_page", "performance"),
        ("Score Breakdown", "scores", "scores"),
        ("Transportation", "module_page", "transportation"),
        ("Communication", "communication", "announcements")
    ], False),

    ("HR Dashboards", [
        ("HR Analytics", "analytics", ""),
        ("Reports", "reports", "")
    ], True),

    ("Employee Records", [
        ("Timeline", "timeline", "timeline"),
        ("Documents", "module_page", "documents"),
        ("Skills", "module_page", "skills"),
        ("Performance", "module_page", "performance"),
        ("Contracts", "module_page", "contracts"),
        ("Assets", "module_page", "assets"),
        ("Trainings", "module_page", "trainings"),
        ("Attendance", "module_page", "attendance"),
        ("Emergency Contacts", "module_page", "emergency"),
        ("Vacations", "module_page", "leaves"),
        ("Task Performance", "task_performance", "task-performance"),
        ("Work Hours", "work_hours", "work-hours"),
        ("Internal Support", "module_page", "support")
    ], False),

    ("Confidential Records", [
        ("HR Notes", "module_page", "hr-notes")
    ], True),

    ("Settings", [
        ("Theme Settings", "preferences", "settings"),
        ("Time & Date", "preferences", "settings"),
        ("Language", "preferences", "settings"),
        ("Change Password", "password_settings", "")
    ], False)

]


SPECIAL_ICONS = {
    "add_employee": ("add-user", "green"),
    "workforce": ("users", "pink"),
    "permissions": ("lock", "purple"),
    "departments": ("building", "teal"),
    "analytics": ("chart", "red"),
    "communication": ("mail", "red"),
    "approvals": ("check", "green"),
    "approval_history": ("clock", "purple"),
    "approved": ("check", "green"),
    "reports": ("file", "teal"),
    "roles": ("users", "purple"),
    "scores": ("target", "red"),
    "profile": ("user", "pink"),
    "preferences": ("settings", "purple"),
    "ticket_status": ("alert", "pink"),
    "create_ticket": ("ticket", "pink"),
    "calendar_page": ("calendar", "teal"),
    "timeline": ("clock", "purple")
}


def visible_menu():

    if not g.user:
        return []

    if g.user["must_change_password"]:
        return []

    result = []

    for group_name, entries, hr_only in GROUPS:

        if hr_only and not admin():
            continue

        items = []

        for label, endpoint, module in entries:

            if module and not allowed(module):
                continue

            if endpoint == "create_ticket":
                if not allowed("tickets", "create"):
                    continue

            if endpoint == "scores":
                if not all(allowed(m) for m in [
                    "tasks", "performance", "kpi"
                ]):
                    continue

            if endpoint == "work_hours":
                if not all(allowed(m) for m in [
                    "attendance", "timesheets", "extra-work"
                ]):
                    continue

            if endpoint == "task_performance":
                if not allowed("tasks"):
                    continue

            if endpoint == "module_page":

                link = url_for(endpoint, module=module)
                icon = MODULES[module]["icon"]
                color = MODULES[module]["color"]

            else:

                link = url_for(endpoint)
                icon, color = SPECIAL_ICONS.get(
                    endpoint, ("file", "teal")
                )

            items.append({
                "label": label,
                "link": link,
                "icon": icon,
                "color": color
            })

        if items:
            result.append({
                "name": group_name,
                "items": items
            })

    return result


def dashboard_tiles():

    tiles = []
    seen = set()

    for group in visible_menu():

        for item in group["items"]:

            if item["link"] not in seen:

                if item["label"] != "Change Password":
                    tiles.append(item)

                seen.add(item["link"])

    order = [
        "My Tasks", "Attendance", "Communication",
        "Ticket Status", "Workforce Management",
        "Performance", "Documents", "Trainings",
        "Internal Support", "Add Employee",
        "Employee Permissions", "Timesheets",
        "Vacations", "HR Analytics", "Assets",
        "Transportation"
    ]

    tiles.sort(
        key=lambda item: (
            order.index(item["label"])
            if item["label"] in order else 100
        )
    )

    return tiles


def prefs():

    defaults = {
        "theme": "Light",
        "language": "English",
        "timezone": "Asia/Dubai",
        "date_format": "%d %B %Y"
    }

    if not g.user:
        return defaults

    item = row("""
        SELECT * FROM preferences WHERE user_id=?
    """, (g.user["id"],))

    return dict(item) if item else defaults


# --- BASE CSS (app.py L1403-L2999) ---
CSS = """


/* STAR LINK ACCOUNT AND DOCUMENT MANAGEMENT */

.saved-document-card {
    background: #f9f8fb;
    border: 1px solid #dedce6;
    border-radius: 10px;
    padding: 22px;
    margin: 16px 0;
}

.saved-document-header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 15px;
}

.saved-document-header h3 {
    color: #30254f;
    margin: 0 0 10px;
}

.saved-document-header p {
    margin: 7px 0;
}

.saved-document-success {
    color: #347c49;
    font-size: 13px;
    font-weight: 600;
}

.document-renewal {
    margin-top: 18px;
}

.document-renewal summary {
    display: inline-block;
    padding: 10px 16px;
    background: #ffffff;
    border: 1px solid #d8d5e1;
    border-radius: 7px;
    color: #30254f;
    font-size: 13px;
    font-weight: 650;
    cursor: pointer;
}

.document-renewal[open] summary {
    margin-bottom: 20px;
}

.document-renewal summary:hover {
    background: #f0edf7;
}

.account-reset-card {
    max-width: 850px;
    margin: 0 auto;
}

.account-reset-details {
    background: #f3f0f9;
    border: 1px solid #ded6ed;
    border-radius: 8px;
    padding: 18px;
    margin: 20px 0;
}

.account-reset-details p {
    margin: 8px 0;
}

.account-reset-error {
    background: #fff0f0;
    border: 1px solid #efc7cc;
    color: #b42318;
    padding: 13px;
    border-radius: 7px;
}

.account-reset-checkbox {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 20px 0;
}

.account-reset-checkbox input {
    width: 18px;
    height: 18px;
}

.account-reset-notice {
    background: #f8f7fb;
    border: 1px solid #dedce6;
    border-radius: 8px;
    padding: 15px;
    margin: 20px 0;
    line-height: 1.6;
}

@media (max-width: 650px) {

    .saved-document-card {
        padding: 16px;
    }

    .saved-document-header {
        flex-direction: column;
    }

    .account-reset-card {
        width: 100%;
    }

}




/* STAR LINK PERSONAL DOCUMENT DESIGN */

.identity-upload-section {
    margin-top: 32px;
    padding-top: 25px;
    border-top: 1px solid #e1dfe8;
}

.identity-section-heading {
    margin-bottom: 22px;
}

.identity-upload-card {
    background: #f9f8fb;
    border: 1px solid #dedce6;
    border-radius: 10px;
    padding: 22px;
    margin-bottom: 18px;
}

.identity-document-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 20px;
}

.identity-document-heading h3 {
    color: #30254f;
    font-size: 17px;
    margin: 0 0 7px;
}

.identity-upload-grid {
    display: grid;
    grid-template-columns: repeat(2,minmax(0,1fr));
    gap: 22px;
}

.identity-upload-grid label {
    color: #17191d;
    font-weight: 650;
    margin-bottom: 9px;
}

.identity-upload-grid input {
    width: 100%;
    background: white;
    min-height: 46px;
    border: 1px solid #d8d8e2;
    border-radius: 7px;
    padding: 12px;
}

.identity-upload-grid input[type=file] {
    border-style: dashed;
    cursor: pointer;
}

.identity-upload-grid input::file-selector-button {
    border: 0;
    background: #30254f;
    color: white;
    padding: 9px 12px;
    border-radius: 5px;
    margin-right: 10px;
    cursor: pointer;
}

.identity-upload-grid small {
    display: block;
    margin-top: 8px;
    color: #667080;
}

.identity-notice {
    background: #f0edf7;
    border: 1px solid #ded6ed;
    border-radius: 8px;
    padding: 16px;
    color: #30254f;
    line-height: 1.6;
    margin-top: 20px;
}

.identity-document-table {
    width: 100%;
    min-width: 680px;
    border-collapse: collapse;
}

.identity-document-table th {
    background: #f3f1f7;
    color: #30254f;
    font-weight: 700;
    text-align: left;
    padding: 15px;
}

.identity-document-table td {
    white-space: normal !important;
    vertical-align: middle !important;
    padding: 15px !important;
    border-bottom: 1px solid #e7e6ed;
    color: #17191d;
}

.identity-document-table tbody tr:hover {
    background: #f8f7fb;
}

@media (max-width: 650px) {

    .identity-upload-grid {
        grid-template-columns: 1fr;
    }

    .identity-upload-card {
        padding: 16px;
    }

    .identity-document-heading {
        align-items: flex-start;
    }

}


[hidden] { display: none !important; }



/* HEADER PROFILE PHOTOGRAPH */

.header-profile-photo {
    width: 46px !important;
    height: 46px !important;
    min-width: 46px;
    flex-shrink: 0;
    border-radius: 50% !important;
    object-fit: cover;
    object-position: center;
    border: 2px solid rgba(255,255,255,0.65);
    background: #ffffff20;
    display: block;
    cursor: pointer;
    transition: border-color 0.2s ease;
}

.header-profile-photo:hover {
    border-color: #ffffff;
}

.header-right {
    display: flex;
    align-items: center;
    gap: 14px;
}

.account-menu summary {
    display: flex;
    align-items: center;
    list-style: none;
    cursor: pointer;
}

.account-menu summary::-webkit-details-marker {
    display: none;
}

.user-details {
    text-align: right;
}

.user-details strong {
    font-weight: 650;
    color: #ffffff;
}

.user-details small {
    font-size: 12px;
    margin-top: 4px;
    color: #ded7eb;
}

@media (max-width: 600px) {

    .header-profile-photo {
        width: 38px !important;
        height: 38px !important;
        min-width: 38px;
    }

    .header-right {
        gap: 8px;
    }

}




/* STAR LINK EMPLOYEE WORKSPACE */

.employee-profile-banner {
    background: linear-gradient(120deg, #30254f, #51416e);
    color: white;
    padding: 32px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 24px;
    margin-bottom: 24px;
}

.employee-profile-banner h2 {
    color: white;
    font-size: 27px;
    margin: 0 0 8px;
}

.employee-profile-banner p {
    color: #e2dced;
    margin: 5px 0;
}

.employee-profile-picture {
    width: 120px;
    height: 120px;
    border-radius: 12px;
    object-fit: cover;
    background: #ffffff20;
    border: 3px solid #ffffff55;
}

.employee-profile-placeholder {
    width: 120px;
    height: 120px;
    border-radius: 12px;
    display: grid;
    place-items: center;
    background: #ffffff20;
    font-size: 44px;
    font-weight: 700;
    color: white;
}

.employee-details-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 16px;
}

.employee-detail {
    background: #f8f8fb;
    border: 1px solid #e2e1e8;
    border-radius: 8px;
    padding: 16px;
    min-width: 0;
}

.employee-detail span {
    display: block;
    color: #667080;
    font-size: 12px;
    margin-bottom: 7px;
}

.employee-detail strong {
    color: #17191d;
    font-size: 15px;
    overflow-wrap: anywhere;
}

.employee-services-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
}

.employee-service {
    background: white;
    border: 1px solid #dedee6;
    border-radius: 10px;
    padding: 23px 15px;
    text-align: center;
    color: #17191d;
    transition: transform .2s, box-shadow .2s;
}

.employee-service:hover {
    transform: translateY(-3px);
    box-shadow: 0 6px 18px #30254f15;
    border-color: #a99bc5;
}

.employee-service svg {
    width: 55px;
    height: 55px;
    margin-bottom: 12px;
}

.employee-service strong {
    display: block;
    font-size: 15px;
    color: #17191d;
}

.employee-service small {
    display: block;
    color: #667080;
    margin-top: 7px;
}

.workflow-document {
    border: 1px solid #dedee6;
    border-radius: 10px;
    padding: 22px;
    background: white;
    margin-bottom: 16px;
}

.workflow-request {
    border: 1px solid #dedee6;
    border-left: 4px solid #7754ac;
    border-radius: 9px;
    padding: 22px;
    margin-bottom: 16px;
    background: white;
}

.workflow-request-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 16px;
}

.workflow-waiting {
    display: inline-block;
    background: #fff3db;
    color: #875a00;
    border-radius: 20px;
    padding: 8px 13px;
    font-size: 12px;
    font-weight: 650;
}

.workflow-progress-track {
    width: 100%;
    height: 10px;
    background: #e9e6ef;
    border-radius: 20px;
    overflow: hidden;
    margin: 15px 0;
}

.workflow-progress-fill {
    height: 100%;
    background: #347c49;
    border-radius: 20px;
}

.workflow-checkbox {
    display: flex;
    align-items: center;
    gap: 10px;
    border: 1px solid #e1e1e8;
    border-radius: 7px;
    padding: 12px;
    margin-bottom: 8px;
}

.workflow-checkbox input {
    width: 18px;
    height: 18px;
    flex-shrink: 0;
}

.workflow-table td {
    white-space: normal !important;
    vertical-align: middle;
    padding: 14px;
}

.workflow-note {
    background: #f3f0f9;
    border: 1px solid #ded6ed;
    border-radius: 8px;
    padding: 15px;
    margin: 15px 0;
    color: #30254f;
}

@media (max-width: 1000px) {

    .employee-services-grid {
        grid-template-columns: repeat(3, minmax(0, 1fr));
    }

    .employee-details-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

}

@media (max-width: 600px) {

    .employee-services-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }

    .employee-details-grid {
        grid-template-columns: 1fr;
    }

    .employee-profile-banner {
        padding: 22px;
        gap: 16px;
    }

    .employee-profile-picture,
    .employee-profile-placeholder {
        width: 90px;
        height: 90px;
    }

    .employee-profile-banner h2 {
        font-size: 22px;
    }

}


/* PROFESSIONAL ATTENDANCE TABLE */


/* ==========================================
   PROFESSIONAL ATTENDANCE TABLE
   ========================================== */

.attendance-table {
    width: 100%;
    min-width: 760px;
    table-layout: fixed;
    border-collapse: separate;
    border-spacing: 0;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 14px;
    background: #ffffff;
}

/* TABLE HEADINGS */

.attendance-table th {
    background: #f3f1f7;
    color: #30254f;
    font-size: 13px;
    font-weight: 700;
    padding: 15px 18px;
    text-align: left;
    vertical-align: middle;
    border-bottom: 1px solid #dedbe7;
    white-space: nowrap;
}

/* COLUMN WIDTHS */

.attendance-table th:nth-child(1) {
    width: 20%;
}

.attendance-table th:nth-child(2) {
    width: 18%;
}

.attendance-table th:nth-child(3) {
    width: 24%;
}

.attendance-table th:nth-child(4) {
    width: 24%;
}

.attendance-table th:nth-child(5) {
    width: 14%;
}

/* CORRECT ROW ALIGNMENT */

.attendance-table td {
    padding: 16px 18px !important;
    vertical-align: top !important;
    text-align: left;
    white-space: normal !important;
    line-height: 1.45 !important;
    height: auto !important;
    color: #17191d;
    border-bottom: 1px solid #e8e8ee;
}

/* REMOVE EXCESSIVE EMPTY SPACING */

.attendance-table td.prewrap {
    white-space: normal !important;
    overflow-wrap: anywhere;
}

.attendance-table td div {
    white-space: normal !important;
}

.attendance-table td p {
    margin: 0 0 6px;
}

/* EMPLOYEE NAME */

.attendance-table td:first-child {
    font-weight: 650;
    color: #222222;
}

/* DATE AND ATTENDANCE TIME */

.attendance-table td:nth-child(2),
.attendance-table td:nth-child(3),
.attendance-table td:nth-child(4) {
    font-variant-numeric: tabular-nums;
}

/* ATTENDANCE PHOTO */

.attendance-table td img {
    width: 145px !important;
    height: 100px !important;
    max-width: 100%;
    object-fit: cover !important;
    border-radius: 8px !important;
    border: 1px solid #dddddd;
    display: block !important;
    margin: 4px 0 6px !important;
    transition: opacity 0.2s ease;
}

.attendance-table td img:hover {
    opacity: 0.85;
}

/* VIEW FULL PHOTO LINK */

.attendance-table td:nth-child(3) a,
.attendance-table td:nth-child(4) a {
    display: inline-flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 3px;
    color: #347c49;
    text-decoration: none;
    font-size: 12px;
    font-weight: 500;
    white-space: normal !important;
}

.attendance-table td small {
    display: block;
    font-size: 12px;
    margin: 0;
    padding: 0;
}

/* PENDING CHECKOUT */

.attendance-table td .muted {
    font-size: 12px;
    color: #788292;
    margin-top: 6px;
    line-height: 1.4;
}

/* STATUS AND ACTIONS */

.attendance-table .inline {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
}

.attendance-table .badge {
    display: inline-block;
    white-space: nowrap;
    font-size: 12px;
    padding: 7px 12px;
    border-radius: 20px;
}

/* ALTERNATING ROW COLORS */

.attendance-table tbody tr {
    background: #ffffff;
}

.attendance-table tbody tr:nth-child(even) {
    background: #faf9fc;
}

.attendance-table tbody tr:hover {
    background: #f5f3fa;
}

/* MOBILE RESPONSIVENESS */

@media screen and (max-width: 768px) {

    .attendance-table {
        min-width: 690px;
        font-size: 13px;
    }

    .attendance-table th,
    .attendance-table td {
        padding: 12px !important;
    }

    .attendance-table td img {
        width: 115px !important;
        height: 85px !important;
    }

}



[hidden] { display: none !important; }

* {
    box-sizing: border-box;
}

:root {
    --purple: #30254f;
    --green: #347c49;
    --background: #e9ecf1;
    --border: #dfe3e9;
    --text: #17191d;
    --muted: #667080;
}

body {
    margin: 0;
    font-family: 'Segoe UI', Arial, sans-serif;
    background: var(--background);
    color: var(--text);
    font-size: 14px;
}

body.soft {
    --background: #e8efeb;
}

body.contrast {
    --background: #ffffff;
    --border: #777777;
    --text: #000000;
}

a {
    text-decoration: none;
    color: #347c49;
}

button, input, select, textarea {
    font: inherit;
}

button {
    cursor: pointer;
}

.header {
    height: 82px;
    background: var(--purple);
    color: white;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 28px;
    position: sticky;
    top: 0;
    z-index: 100;
    box-shadow: 0 3px 12px #0002;
}

.header-left, .header-right {
    display: flex;
    align-items: center;
    gap: 15px;
}

.header-brand {
    position: absolute;
    left: 50%;
    transform: translateX(-50%);
    background: transparent !important;
    border: none;
    box-shadow: none;
    padding: 0;
}

.company-logo {
    width: 245px;
    max-height: 62px;
    object-fit: contain;
    background: transparent !important;
    display: block;
}

.brand-fallback {
    color: white;
    font-size: 29px;
    font-weight: 800;
    letter-spacing: 3px;
    background: transparent;
}

.header-button {
    background: transparent;
    color: white;
    border: none;
    font-size: 25px;
    padding: 8px;
}

.header-button:hover {
    background: #ffffff20;
    border-radius: 5px;
}

.header-right small {
    color: #d3cbe5;
    display: block;
    margin-top: 4px;
}

.avatar {
    width: 43px;
    height: 43px;
    border-radius: 50%;
    background: #ffffff25;
    color: white;
    display: grid;
    place-items: center;
    font-weight: bold;
}

.account-menu {
    position: relative;
}

.account-menu summary {
    cursor: pointer;
    list-style: none;
}

.account-dropdown {
    position: absolute;
    right: 0;
    top: 52px;
    min-width: 200px;
    background: white;
    padding: 12px;
    border-radius: 7px;
    box-shadow: 0 8px 25px #0002;
}

.account-dropdown a,
.account-dropdown button {
    color: black;
    background: white;
    display: block;
    width: 100%;
    padding: 12px;
    text-align: left;
    border: none;
}

.sidebar {
    position: fixed;
    top: 82px;
    bottom: 0;
    left: 0;
    width: 310px;
    max-width: 90vw;
    background: white;
    color: black;
    overflow-y: auto;
    padding: 20px;
    z-index: 95;
    transform: translateX(-100%);
    transition: transform .2s ease;
    border-right: 1px solid var(--border);
}

.sidebar.visible {
    transform: translateX(0);
}

.sidebar-brand {
    background: var(--purple);
    padding: 15px;
    border-radius: 7px;
    margin-bottom: 20px;
}

.sidebar-brand img {
    width: 100%;
}

.sidebar-label {
    color: #667080;
    font-size: 11px;
    letter-spacing: 2px;
    margin-bottom: 16px;
}

.nav-link {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px;
    color: #111111;
    border-radius: 5px;
    font-weight: 500;
}

.nav-link:hover {
    background: #eeeaf7;
    color: black;
}

.nav-link svg {
    width: 22px;
    height: 22px;
    color: #6d5993;
    flex-shrink: 0;
}

.nav-group {
    border-bottom: 1px solid #eeeeee;
}

.nav-group summary {
    color: #111111;
    cursor: pointer;
    font-weight: 700;
    padding: 15px 9px;
}

.nav-group .nav-link {
    padding-left: 24px;
    font-size: 13px;
}

.overlay {
    position: fixed;
    inset: 82px 0 0;
    z-index: 90;
    background: #0004;
    display: none;
}

.overlay.visible {
    display: block;
}

.main {
    max-width: 1560px;
    margin: auto;
    padding: 28px 30px;
    min-height: 80vh;
}

h1 {
    font-size: 30px;
    margin: 0 0 10px;
    letter-spacing: -.6px;
}

h2 {
    font-size: 19px;
    margin: 0 0 16px;
}

p {
    line-height: 1.6;
}

.muted {
    color: var(--muted);
    font-size: 13px;
}

.breadcrumb {
    color: var(--muted);
    font-size: 12px;
    margin-bottom: 22px;
}

.page-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 16px;
    margin-bottom: 24px;
}

.dashboard-welcome {
    margin-bottom: 23px;
}

.dashboard-search {
    max-width: 450px;
    margin-bottom: 23px;
}

.metro-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0,1fr));
    gap: 16px;
}

.metro-tile {
    background: white;
    border: 1px solid var(--border);
    border-radius: 8px;
    aspect-ratio: 1/1;
    min-height: 150px;
    padding: 18px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 17px;
    text-align: center;
    color: black;
    transition: transform .18s, box-shadow .18s;
}

.metro-tile:hover {
    transform: translateY(-4px);
    box-shadow: 0 10px 25px #30254f20;
    border-color: #b6a6ce;
}

.metro-icon {
    width: 68%;
    max-width: 120px;
    aspect-ratio: 1;
}

.metro-icon svg {
    width: 100%;
    height: 100%;
}

.metro-title {
    font-size: 16px;
    font-weight: 750;
    color: #111111;
}

.red { color: #e52b45; }
.pink { color: #df1168; }
.teal { color: #347f86; }
.green { color: #398849; }
.purple { color: #7754ac; }
.orange { color: #df8647; }

.metro-wide {
    grid-column: span 3;
    background: var(--purple);
    color: white;
    border-radius: 8px;
    padding: 25px;
    display: flex;
    flex-direction: column;
    justify-content: center;
}

.metro-wide h2 {
    color: white;
    font-size: 23px;
}

.workspace-stats {
    display: grid;
    grid-template-columns: repeat(4,minmax(0,1fr));
    gap: 15px;
}

.workspace-stat {
    text-align: center;
    color: white;
}

.workspace-stat svg {
    width: 38px;
    height: 38px;
}

.workspace-stat-number {
    font-size: 27px;
    font-weight: 750;
    margin: 6px 0;
}

.workspace-stat-label {
    font-size: 12px;
    color: #e7e1f2;
}

.card {
    background: white;
    color: black;
    padding: 24px;
    border: 1px solid var(--border);
    border-radius: 9px;
    margin-bottom: 20px;
    box-shadow: 0 2px 8px #00000004;
}

.stat-grid {
    display: grid;
    grid-template-columns:
        repeat(auto-fit,minmax(160px,1fr));
    gap: 16px;
    margin: 20px 0;
}

.stat {
    padding: 21px;
    background: white;
    border: 1px solid var(--border);
    border-radius: 8px;
    color: #111111;
}

.stat-number {
    font-size: 32px;
    font-weight: 750;
    color: var(--purple);
    margin-top: 8px;
}

.two-columns {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 20px;
}

.btn {
    padding: 11px 17px;
    background: var(--green);
    color: white;
    border: 1px solid transparent;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 650;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
}

.btn:hover {
    filter: brightness(.92);
}

.btn-purple {
    background: var(--purple);
}

.btn-red {
    background: #c63245;
}

.btn-light {
    background: #f0f2f5;
    color: #222222;
    border-color: var(--border);
}

.btn-small {
    font-size: 12px;
    padding: 7px 10px;
}

.btn-block {
    width: 100%;
}

.inline {
    display: inline-flex;
    gap: 7px;
    flex-wrap: wrap;
    align-items: center;
}

.inline select {
    width: auto;
}

label {
    display: block;
    font-size: 13px;
    font-weight: 650;
    color: black;
    margin-bottom: 8px;
}

input, select, textarea {
    width: 100%;
    background: white;
    border: 1px solid #d2d7de;
    color: black;
    padding: 12px;
    border-radius: 6px;
    outline: none;
}

input:focus, select:focus, textarea:focus {
    border-color: #8670a9;
    box-shadow: 0 0 0 3px #8670a915;
}

input[type=checkbox] {
    width: 18px;
    height: 18px;
    accent-color: #347c49;
}

input:disabled {
    opacity: .35;
}

textarea {
    min-height: 105px;
    resize: vertical;
}

.form-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
}

.form-group {
    margin-bottom: 16px;
}

.full {
    grid-column: 1/-1;
}

.table-wrap {
    overflow-x: auto;
}

table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}

th {
    text-align: left;
    color: #454653;
    background: #f3f1f7;
    padding: 14px;
    white-space: nowrap;
}

td {
    color: #111111;
    padding: 15px 14px;
    border-bottom: 1px solid #edf0f3;
    vertical-align: middle;
    overflow-wrap: anywhere;
}

tbody tr:hover {
    background: #faf9fc;
}

.permission-table td:not(:first-child),
.permission-table th:not(:first-child) {
    text-align: center;
}

.toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    margin-bottom: 18px;
}

.toolbar input {
    max-width: 350px;
}

.badge {
    display: inline-block;
    padding: 6px 10px;
    background: #edf0f4;
    color: #444444;
    font-size: 11px;
    font-weight: bold;
    border-radius: 20px;
}

.badge.approved,
.badge.verified,
.badge.completed,
.badge.resolved {
    background: #e1f3e6;
    color: #26653b;
}

.badge.pending,
.badge.open,
.badge.in-progress {
    background: #fff0d4;
    color: #8b601a;
}

.badge.rejected,
.badge.disabled,
.badge.high {
    background: #fce4e9;
    color: #ad2d3c;
}

.flash {
    padding: 15px;
    background: #e6f5eb;
    color: #2d6940;
    border: 1px solid #cce3d2;
    border-radius: 6px;
    margin-bottom: 20px;
}

.flash.error {
    background: #fde7eb;
    color: #ad2d3c;
    border-color: #f0ccd3;
}

.empty {
    padding: 30px;
    text-align: center;
    color: #687080;
}

.activity {
    border-bottom: 1px solid #eeeeee;
    padding: 15px 0;
}

.clock {
    color: #347c49;
    font-size: 34px;
    font-weight: 750;
    margin: 16px 0;
}

.prewrap {
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

.progress {
    height: 10px;
    background: #eeeeee;
    border-radius: 10px;
    overflow: hidden;
}

.progress div {
    background: #4b9060;
    height: 100%;
}

.auth-layout {
    display: grid;
    grid-template-columns: 1fr 1fr;
    min-height: 100vh;
}

.auth-banner {
    background: var(--purple);
    color: white;
    padding: 65px;
    display: flex;
    flex-direction: column;
    justify-content: center;
}

.auth-banner img {
    width: 100%;
    max-width: 500px;
    max-height: none;
    margin-bottom: 45px;
    background: transparent;
}

.auth-banner h1 {
    color: white;
    font-size: 47px;
    line-height: 1.2;
    margin-top: 30px;
}

.auth-banner p {
    color: #e3ddee;
    font-size: 16px;
}

.auth-panel {
    display: grid;
    place-items: center;
    padding: 25px;
}

.auth-box {
    background: white;
    padding: 35px;
    border-radius: 12px;
    width: 100%;
    max-width: 550px;
    border: 1px solid var(--border);
}

.mobile-brand {
    display: none;
}

.footer {
    text-align: center;
    color: #697080;
    padding: 25px;
    font-size: 12px;
}

@media(max-width:1250px) {

    .metro-grid {
        grid-template-columns: repeat(4,minmax(0,1fr));
    }

    .metro-wide {
        grid-column: span 2;
    }

    .workspace-stats {
        grid-template-columns: repeat(2,1fr);
    }

}

@media(max-width:760px) {

    .header {
        height: 70px;
        padding: 10px;
    }

    .company-logo {
        width: 165px;
    }

    .brand-fallback {
        font-size: 21px;
    }

    .user-details, .desktop-only {
        display: none;
    }

    .sidebar {
        top: 70px;
    }

    .overlay {
        top: 70px;
    }

    .main {
        padding: 17px 13px;
    }

    .metro-grid {
        grid-template-columns: repeat(2,minmax(0,1fr));
        gap: 11px;
    }

    .metro-tile {
        min-height: 145px;
        padding: 13px;
    }

    .metro-title {
        font-size: 14px;
    }

    .metro-icon {
        max-width: 90px;
    }

    .metro-wide {
        grid-column: span 2;
    }

    .form-grid,
    .two-columns,
    .auth-layout {
        grid-template-columns: 1fr;
    }

    .auth-banner {
        display: none;
    }

    .mobile-brand {
        display: block;
        background: var(--purple);
        padding: 15px;
        border-radius: 6px;
        margin-bottom: 20px;
    }

    .mobile-brand img {
        width: 100%;
    }

    .auth-box {
        padding: 23px;
    }

    .auth-panel {
        padding: 15px;
    }

    .card {
        padding: 17px;
    }

    h1 {
        font-size: 25px;
    }

}

"""


# --- BASE LAYOUT, PAGE RENDERER & TABLE HELPERS (app.py L3008-L3787) ---
LAYOUT = """

<!DOCTYPE html>
<html lang="en">

<head>
<meta charset="UTF-8">
<meta name="viewport"
content="width=device-width,initial-scale=1">

<title>{{ title }} | STAR LINK</title>

<style>
""" + CSS + """
</style>
</head>

<body class="{{ preference.theme|lower }}">

{% macro token() %}
<input type="hidden" name="csrf" value="{{ csrf() }}">
{% endmacro %}

{% macro icon(name) %}
<svg viewBox="0 0 100 100" aria-hidden="true">
{{ icons.get(name,icons['file'])|safe }}
</svg>
{% endmacro %}

{% macro brand() %}
{% if logo %}
<img class="company-logo" src="{{ logo }}" alt="STAR LINK">
{% else %}
<span class="brand-fallback">STAR LINK</span>
{% endif %}
{% endmacro %}

{% macro badge(value) %}
<span class="badge {{ (value or '')|lower|replace(' ','-') }}">
{{ value or '—' }}
</span>
{% endmacro %}

{% macro input_field(f,value='',readonly=false) %}

<div class="form-group {{ 'full' if f.kind=='textarea' else '' }}">

<label>{{ f.label }}</label>

{% if f.kind=='select' %}

<select name="{{ f.name }}"
{{ 'required' if f.required else '' }}
{{ 'disabled' if readonly else '' }}>

{% for option in f.options %}
<option value="{{ option }}"
{{ 'selected' if value|string==option|string else '' }}>
{{ option }}
</option>
{% endfor %}

</select>

{% elif f.kind=='textarea' %}

<textarea name="{{ f.name }}"
{{ 'required' if f.required else '' }}
{{ 'readonly' if readonly else '' }}>{{ value or '' }}</textarea>

{% else %}

<input name="{{ f.name }}" type="{{ f.kind }}"
value="{{ value if value is not none else '' }}"
{{ 'required' if f.required else '' }}
{{ 'readonly' if readonly else '' }}
{% if f.kind=='number' %}min="0" step="0.01"{% elif f.kind=='time' %}step="1"{% endif %}>

{% endif %}

</div>

{% endmacro %}

{% macro employee_picker(staff,selected=none) %}
{% if admin() %}
<div class="form-group">
<label>Select Employee</label>
<select name="user_id" required>
{% for employee in staff %}
<option value="{{ employee.id }}"
{{ 'selected' if selected==employee.id else '' }}>
{{ employee.name }} — {{ employee.employee_code or '' }}
</option>
{% endfor %}
</select>
</div>
{% endif %}
{% endmacro %}

{% macro search() %}
<input placeholder="Search records..."
oninput="searchTable(this)">
{% endmacro %}

{% macro permission_matrix(names,current) %}

<div class="table-wrap">
<table class="permission-table">
<thead>
<tr>
<th>Portal Module</th>
<th>View</th>
<th>Create</th>
<th>Edit</th>
<th>Delete</th>
</tr>
</thead>

<tbody>

{% for module,label in names.items() %}
{% set p=current.get(module,{}) %}

<tr>

<td><strong>{{ label }}</strong></td>

<td>
<input type="checkbox"
name="{{ module }}_view"
value="1"
data-view
onchange="permissionChange(this)"
aria-label="{{ label }} view"
{{ 'checked' if p.get('can_view',0) else '' }}>
</td>

{% for action in ['create','edit','delete'] %}
{% set available=action in supported_actions(module) %}

<td>
<input type="checkbox"
name="{{ module }}_{{ action }}"
value="1"
data-action
data-supported="{{ 1 if available else 0 }}"
aria-label="{{ label }} {{ action }}"
{{ 'checked' if available and
p.get('can_'+action,0) and p.get('can_view',0) else '' }}
{{ 'disabled' if not available or
not p.get('can_view',0) else '' }}>
</td>

{% endfor %}

</tr>

{% endfor %}

</tbody>
</table>
</div>

{% endmacro %}

{% if g.user %}

<header class="header">

<div class="header-left">

<button class="header-button"
onclick="toggleMenu()"
aria-label="Open menu">☰</button>

<a class="header-button desktop-only"
href="{{ url_for('dashboard') }}">⌂</a>

<button class="header-button desktop-only"
onclick="focusSearch()"
aria-label="Search">⌕</button>

</div>

<a class="header-brand"
href="{{ url_for('dashboard') }}">
{{ brand() }}
</a>

<div class="header-right">


{% if not g.user.must_change_password
and request.endpoint not in
['profile_details','first_onboarding','password_settings'] %}

<button

    type="button"

    id="sl-theme-switch"

    class="sl-theme-switch"

    title="{{ 'Switch to Light Mode'
              if preference.theme=='Dark'
              else 'Switch to Dark Mode' }}"

    aria-label="{{ 'Switch to Light Mode'
              if preference.theme=='Dark'
              else 'Switch to Dark Mode' }}"

    aria-pressed="{{ 'true'
                     if preference.theme=='Dark'
                     else 'false' }}"

    data-url="{{ url_for('sl_save_theme') }}"

    data-csrf="{{ csrf() }}"

>

    <!-- MOON ICON -->

    <svg
        class="sl-moon"
        viewBox="0 0 24 24"
        aria-hidden="true"
    >

        <path d="
            M20.9 13.35
            A9 9 0 0 1 10.65 3.1
            A9 9 0 1 0 20.9 13.35
            Z
        "></path>

    </svg>


    <!-- SUN ICON -->

    <svg
        class="sl-sun"
        viewBox="0 0 24 24"
        aria-hidden="true"
    >

        <circle cx="12" cy="12" r="4"></circle>

        <path d="
            M12 2v2
            M12 20v2
            M2 12h2
            M20 12h2
            M4.93 4.93l1.42 1.42
            M17.65 17.65l1.42 1.42
            M19.07 4.93l-1.42 1.42
            M6.35 17.65l-1.42 1.42
        "></path>

    </svg>

</button>

{% endif %}



<div class="user-details">
<strong>{{ g.user.name }}</strong>
<small>
{{ 'HR Administrator' if admin() else 'Employee' }}
</small>
</div>

<details class="account-menu">

<summary>


{% if header_photo_available() %}

    <img
        class="avatar header-profile-photo"
        src="{{ url_for('profile_picture', uid=g.user.id) }}"
        alt="Your profile picture"
        title="My Account"
    >

{% else %}

    <div class="avatar">
        {{ g.user.name[:1]|upper }}
    </div>

{% endif %}


</summary>

<div class="account-dropdown">

{% if allowed('profile') and not g.user.must_change_password %}


<a href="{{ url_for('profile') }}">
    My Profile
</a>

<a href="{{ url_for('dashboard') }}">
    My Workspace
</a>


{% endif %}

<a href="{{ url_for('password_settings') }}">
Change Password
</a>

<form method="post" action="{{ url_for('logout') }}">
{{ token() }}
<button>Sign Out</button>
</form>

</div>
</details>

</div>

</header>

<div class="overlay" id="overlay" onclick="closeMenu()"></div>

<aside class="sidebar" id="sidebar">

<div class="sidebar-brand">{{ brand() }}</div>
<div class="sidebar-label">COMPANY WORKSPACE</div>

<a class="nav-link" href="{{ url_for('dashboard') }}">
⌂ Main Menu
</a>

{% for group in menu %}

<details class="nav-group">

<summary>{{ group.name }}</summary>

{% for item in group['items'] %}

<a class="nav-link" href="{{ item.link }}">
{{ icon(item.icon) }}
{{ item.label }}
</a>

{% endfor %}

</details>

{% endfor %}

<br>

<form method="post" action="{{ url_for('logout') }}">
{{ token() }}
<button class="btn btn-red btn-block">Sign Out</button>
</form>

</aside>

<main class="main">

{% if request.endpoint!='dashboard' %}

<div class="breadcrumb">
<a href="{{ url_for('dashboard') }}">Main Menu</a>
/ {{ title }}
</div>

{% endif %}

{% for category,message in get_flashed_messages(with_categories=true) %}
<div class="flash {{ category }}">{{ message }}</div>
{% endfor %}

<!-- CONTENT -->

</main>

<footer class="footer">
STAR LINK · Human Resources & Workforce Management
</footer>

{% else %}

<div class="auth-layout">

<section class="auth-banner">

{{ brand() }}

<h1>Your Company.<br>Your People.<br>Your Workspace.</h1>

<p>
A centralized employee management platform
designed to connect people, streamline operations
and support employee welfare.
</p>

<p>
Human Resources · Workforce Management<br>
Attendance · Documents · Performance<br>
Employee Services · Internal Support
</p>

</section>

<section class="auth-panel">

<div class="auth-box">

<div class="mobile-brand">{{ brand() }}</div>

{% for category,message in get_flashed_messages(with_categories=true) %}
<div class="flash {{ category }}">{{ message }}</div>
{% endfor %}

<!-- AUTH -->

</div>

</section>

</div>

{% endif %}

<script>

function toggleMenu() {
    document.getElementById("sidebar").classList.toggle("visible");
    document.getElementById("overlay").classList.toggle("visible");
}

function closeMenu() {
    document.getElementById("sidebar")?.classList.remove("visible");
    document.getElementById("overlay")?.classList.remove("visible");
}

document.addEventListener("keydown", e => {
    if(e.key === "Escape") closeMenu();
});

function searchTable(input) {
    const card = input.closest(".card");
    if(!card) return;
    const value = input.value.toLowerCase();

    card.querySelectorAll("tbody tr").forEach(tr => {
        tr.style.display =
        tr.innerText.toLowerCase().includes(value)
        ? "" : "none";
    });
}

function filterTiles(input) {
    const value = input.value.toLowerCase();

    document.querySelectorAll(".metro-tile").forEach(tile => {
        tile.style.display =
        tile.innerText.toLowerCase().includes(value)
        ? "" : "none";
    });
}

function focusSearch() {
    const input = document.getElementById("dashboardSearch");

    if(input) {
        input.focus();
    } else {
        window.location.href =
        {{ url_for('dashboard')|tojson }} + "#dashboardSearch";
    }
}

function permissionChange(input) {
    const tr = input.closest("tr");
    const view = tr.querySelector("[data-view]");

    tr.querySelectorAll("[data-action]").forEach(box => {
        if(box.dataset.supported !== "1") return;

        box.disabled = !view.checked;

        if(!view.checked) box.checked = false;
    });
}

function allViews(value) {
    document.querySelectorAll("[data-view]").forEach(box => {
        box.checked = value;
        permissionChange(box);
    });
}

function updateClock() {
    document.querySelectorAll(".live-clock").forEach(clock => {
        clock.textContent = new Date().toLocaleTimeString("en-GB", {
            timeZone: "Asia/Dubai"
        });
    });

    document.querySelectorAll(".display-clock").forEach(clock => {
        clock.textContent = new Date().toLocaleTimeString("en-GB", {
            timeZone: {{ preference.timezone|tojson }}
        });
    });
}

setInterval(updateClock, 1000);
updateClock();

</script>



<script>

(() => {

    const button = document.getElementById(
        "sl-theme-switch"
    );

    if (!button) return;

    button.addEventListener("click", async () => {

        const currentDark =
            document.body.classList.contains("dark");

        const nextTheme =
            currentDark ? "Light" : "Dark";

        button.disabled = true;

        try {

            const data = new URLSearchParams({

                csrf: button.dataset.csrf,

                theme: nextTheme

            });

            const response = await fetch(

                button.dataset.url,

                {

                    method: "POST",

                    credentials: "same-origin",

                    headers: {

                        "Content-Type":
                            "application/x-www-form-urlencoded"

                    },

                    body: data

                }

            );

            if (
                !response.ok
                || response.redirected
            ) {

                throw new Error(
                    "Unable to save theme preference."
                );

            }

            const result = await response.json();

            if (
                !["Light", "Dark"].includes(
                    result.theme
                )
            ) {

                throw new Error(
                    "Invalid theme response."
                );

            }

            document.body.classList.remove(

                "light",

                "dark",

                "soft",

                "contrast"

            );

            document.body.classList.add(
                result.theme.toLowerCase()
            );

            const isDark =
                result.theme === "Dark";

            const label = isDark

                ? "Switch to Light Mode"

                : "Switch to Dark Mode";

            button.title = label;

            button.setAttribute(
                "aria-label",
                label
            );

            button.setAttribute(
                "aria-pressed",
                String(isDark)
            );

            const themeSelect =
                document.querySelector(
                    'select[name="theme"]'
                );

            if (themeSelect) {

                themeSelect.value = result.theme;

            }

        } catch (error) {

            window.alert(

                "Theme could not be saved. " +

                "Please refresh the page and try again."

            );

        } finally {

            button.disabled = false;

        }

    });

})();

</script>


</body>
</html>

"""


def page(title, content, **context):

    template = LAYOUT.replace(
        "<!-- CONTENT -->", content
    ).replace(
        "<!-- AUTH -->", content
    )

    return render_template_string(
        template,
        title=title,
        logo=LOGO,
        icons=ICONS,
        menu=visible_menu(),
        preference=prefs(),
        today=today(),
        **context
    )


TABLE = """

<div class="card">

<div class="toolbar">
<h2>{{ table_title }}</h2>
{{ search() }}
</div>

<div class="table-wrap">

<table>

<thead>
<tr>
{% for label,key in columns %}
<th>{{ label }}</th>
{% endfor %}
</tr>
</thead>

<tbody>

{% for item in records %}

<tr>

{% for label,key in columns %}

<td>

{% if key in ['status','decision'] %}
{{ badge(item[key]) }}
{% else %}
{{ item[key] if item[key] is not none else '—' }}
{% endif %}

</td>

{% endfor %}

</tr>

{% else %}

<tr>
<td colspan="{{ columns|length }}" class="empty">
No records available.
</td>
</tr>

{% endfor %}

</tbody>

</table>
</div>
</div>

"""


def table_page(title, records, columns, description=""):

    return page(
        title,
        """
        <h1>{{ title }}</h1>
        <p class="muted">{{ description }}</p>
        """ + TABLE,
        table_title=title,
        records=records,
        columns=columns,
        description=description
    )
