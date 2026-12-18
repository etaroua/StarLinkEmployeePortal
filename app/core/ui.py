from flask import g, render_template_string, url_for

from config import LOGO, WEBSITE_LOGO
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



# Logical enterprise HRMS categories. Each entry: (label, endpoint, module, hr_only)
GROUPS = [

    ("Employee Management", [
        ("Workforce Management", "workforce", "", True),
        ("Add Employee", "add_employee", "", True),
        ("Departments", "departments", "", True),
        ("Roles", "roles", "", True),
        ("Profile", "profile", "profile", False),
    ], False),

    ("Attendance & Timesheets", [
        ("Attendance", "module_page", "attendance", False),
        ("Timesheets", "module_page", "timesheets", False),
        ("Work Hours", "work_hours", "work-hours", False),
        ("Extra Work", "module_page", "extra-work", False),
    ], False),

    ("Leave & Vacations", [
        ("Vacations", "module_page", "leaves", False),
        ("Team Calendar", "calendar_page", "", True),
    ], False),

    ("Performance Management", [
        ("Performance", "module_page", "performance", False),
        ("KPI", "module_page", "kpi", True),
        ("Score Breakdown", "scores", "scores", False),
        ("Task Performance", "task_performance", "task-performance", False),
        ("My Tasks", "module_page", "tasks", False),
    ], False),

    ("Recruitment & Onboarding", [
        ("Onboarding", "module_page", "onboarding", False),
        ("Approvals", "approvals", "", True),
        ("Approval History", "approval_history", "", True),
        ("Approved Requests", "approved", "", True),
    ], False),

    ("Documents & Contracts", [
        ("Documents", "module_page", "documents", False),
        ("Contracts", "module_page", "contracts", False),
        ("Emergency Contacts", "module_page", "emergency", False),
        ("Timeline", "timeline", "timeline", False),
    ], False),

    ("Communication", [
        ("Communication", "communication", "announcements", False),
    ], False),

    ("Tickets & Support", [
        ("Create Ticket", "create_ticket", "tickets", False),
        ("All Tickets", "module_page", "tickets", False),
        ("Ticket Status", "ticket_status", "tickets", False),
        ("Internal Support", "module_page", "support", False),
        ("Ticket Approvals", "ticket_approvals", "", True),
    ], False),

    ("Training & Development", [
        ("Trainings", "module_page", "trainings", False),
        ("Skills", "module_page", "skills", False),
    ], False),

    ("Assets & Transportation", [
        ("Assets", "module_page", "assets", False),
        ("Transportation", "module_page", "transportation", False),
    ], False),

    ("Reports & Analytics", [
        ("HR Analytics", "analytics", "", True),
        ("Reports", "reports", "", True),
        ("Audit Trail", "audit_trail", "", True),
    ], False),

    ("Administration & Permissions", [
        ("Employee Permissions", "permissions", "", True),
        ("HR Notes", "module_page", "hr-notes", True),
        ("Theme Settings", "preferences", "settings", False),
        ("Time & Date", "preferences", "settings", False),
        ("Language", "preferences", "settings", False),
        ("Change Password", "password_settings", "", False),
    ], False),

]


SPECIAL_ICONS = {
    "add_employee": ("add-user", "mono"),
    "workforce": ("users", "mono"),
    "permissions": ("lock", "mono"),
    "departments": ("building", "mono"),
    "analytics": ("chart", "mono"),
    "communication": ("mail", "mono"),
    "approvals": ("check", "mono"),
    "approval_history": ("clock", "mono"),
    "approved": ("check", "mono"),
    "reports": ("file", "mono"),
    "roles": ("users", "mono"),
    "scores": ("target", "mono"),
    "profile": ("user", "mono"),
    "preferences": ("settings", "mono"),
    "ticket_status": ("alert", "mono"),
    "create_ticket": ("ticket", "mono"),
    "calendar_page": ("calendar", "mono"),
    "timeline": ("clock", "mono"),
    "ticket_approvals": ("check", "mono"),
    "audit_trail": ("file", "mono"),
    "password_settings": ("lock", "mono"),
}


def visible_menu():

    if not g.user:
        return []

    if g.user["must_change_password"]:
        return []

    result = []

    for group_name, entries, group_hr_only in GROUPS:

        if group_hr_only and not admin():
            continue

        items = []

        for entry in entries:

            if len(entry) == 4:
                label, endpoint, module, item_hr_only = entry
            else:
                label, endpoint, module = entry
                item_hr_only = False

            if item_hr_only and not admin():
                continue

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
                color = "mono"

            else:

                link = url_for(endpoint)
                icon, color = SPECIAL_ICONS.get(
                    endpoint, ("file", "mono")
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


# --- ENTERPRISE MONOCHROME DESIGN SYSTEM CSS ---
CSS = """
/* STAR LINK ENTERPRISE HRMS — STRICT MONOCHROME DESIGN SYSTEM */
:root {
    --bg: #FFFFFF;
    --bg-secondary: #F5F5F5;
    --surface: #FFFFFF;
    --surface-subtle: #FAFAFA;
    --text: #111111;
    --text-secondary: #555555;
    --text-muted: #737373;
    --border: #E5E5E5;
    --border-strong: #CCCCCC;
    --border-dark: #111111;
    --nav-bg: #111111;
    --nav-surface: #1C1C1C;
    --nav-border: #262626;
    --nav-text: #F5F5F5;
    --nav-muted: #A3A3A3;
    --btn-primary-bg: #111111;
    --btn-primary-text: #FFFFFF;
    --btn-primary-hover: #2E2E2E;
    --radius-sm: 4px;
    --radius-md: 6px;
    --sidebar-w: 256px;
    --sidebar-w-collapsed: 64px;
    --header-h: 56px;
    --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;
}

body.dark {
    --bg: #111111;
    --bg-secondary: #181818;
    --surface: #1A1A1A;
    --surface-subtle: #202020;
    --text: #F5F5F5;
    --text-secondary: #C4C4C4;
    --text-muted: #999999;
    --border: #2E2E2E;
    --border-strong: #444444;
    --border-dark: #F5F5F5;
    --nav-bg: #0A0A0A;
    --nav-surface: #1F1F1F;
    --nav-border: #242424;
    --nav-text: #F5F5F5;
    --nav-muted: #8E8E8E;
    --btn-primary-bg: #F5F5F5;
    --btn-primary-text: #111111;
    --btn-primary-hover: #DCDCDC;
}

body.soft {
    --bg: #F5F5F5;
    --bg-secondary: #EEEEEE;
}

body.contrast {
    --border: #111111;
    --border-strong: #111111;
    --text-secondary: #222222;
}

*, *::before, *::after { box-sizing: border-box; }
[hidden] { display: none !important; }

html, body {
    margin: 0;
    padding: 0;
    min-height: 100%;
    font-family: var(--font-sans);
    font-size: 13.5px;
    line-height: 1.5;
    color: var(--text);
    background: var(--bg-secondary);
    -webkit-font-smoothing: antialiased;
}

a { color: var(--text); text-decoration: none; }
a:hover { text-decoration: underline; }
img { max-width: 100%; }

h1, h2, h3, h4 {
    margin: 0 0 8px;
    color: var(--text);
    font-weight: 600;
    letter-spacing: -0.015em;
}
h1 { font-size: 22px; font-weight: 700; line-height: 1.25; }
h2 { font-size: 15px; font-weight: 600; line-height: 1.35; }
h3 { font-size: 13.5px; font-weight: 600; }
p { margin: 0 0 10px; }
small, .muted { color: var(--text-secondary); font-size: 12.5px; }
.prewrap { white-space: pre-wrap; word-break: break-word; }

.red, .green { color: var(--text); font-weight: 600; }
.red::before { content: "● "; font-size: 9px; vertical-align: middle; }

.inline { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }

.company-logo {
    display: block;
    height: 28px;
    width: auto;
    max-width: 150px;
    object-fit: contain;
}
.sidebar-brand .company-logo {
    height: 30px;
    max-width: 44px;
    background: #FFFFFF;
    border-radius: var(--radius-sm);
    padding: 4px;
    flex-shrink: 0;
}
.header .company-logo {
    height: 28px;
    max-width: 40px;
}
body.dark .header .company-logo {
    background: #FFFFFF;
    border-radius: var(--radius-sm);
    padding: 3px;
}
.auth-wide-logo {
    display: block;
    height: 72px;
    width: auto;
    max-width: 100%;
    object-fit: contain;
}
.brand-fallback {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--text);
}
.sidebar-brand .brand-fallback,
.auth-banner .brand-fallback { color: #FFFFFF; }

/* TOP NAVIGATION BAR */
.header {
    position: fixed;
    top: 0;
    left: var(--sidebar-w);
    right: 0;
    height: var(--header-h);
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 24px;
    z-index: 100;
    transition: left 0.2s ease;
}
body.sidebar-collapsed .header { left: var(--sidebar-w-collapsed); }
.header-left { display: flex; align-items: center; gap: 12px; min-width: 0; }
.header-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    text-decoration: none !important;
    color: var(--text);
    white-space: nowrap;
}
.header-app-meta {
    display: flex;
    flex-direction: column;
    line-height: 1.15;
    padding-left: 10px;
    border-left: 1px solid var(--border);
}
.header-app-name {
    font-size: 12.5px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text);
}
.header-app-sub { font-size: 10.5px; color: var(--text-muted); letter-spacing: 0.03em; }
.header-right { display: flex; align-items: center; gap: 8px; }
.header-clock {
    font-size: 11.5px;
    color: var(--text-muted);
    font-variant-numeric: tabular-nums;
    padding-right: 10px;
    border-right: 1px solid var(--border);
    white-space: nowrap;
}
.header-button, .sl-theme-switch, .header-icon-link {
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 34px;
    height: 34px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--surface);
    color: var(--text);
    cursor: pointer;
    padding: 0;
    text-decoration: none !important;
    transition: background 0.15s ease, border-color 0.15s ease;
}
.header-button:hover, .sl-theme-switch:hover, .header-icon-link:hover {
    background: var(--bg-secondary);
    border-color: var(--border-dark);
}
.header-button svg, .sl-theme-switch svg, .header-icon-link svg {
    width: 16px;
    height: 16px;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.75;
    stroke-linecap: round;
    stroke-linejoin: round;
}
.sl-theme-switch .sl-sun { display: none; }
body.dark .sl-theme-switch .sl-moon { display: none; }
body.dark .sl-theme-switch .sl-sun { display: block; }

.notif-count-badge {
    position: absolute;
    top: -4px;
    right: -4px;
    min-width: 16px;
    height: 16px;
    padding: 0 4px;
    border-radius: 3px;
    background: var(--text);
    color: var(--bg);
    font-size: 10px;
    font-weight: 700;
    line-height: 16px;
    text-align: center;
    font-variant-numeric: tabular-nums;
}
.user-details {
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    line-height: 1.2;
    margin-left: 6px;
    white-space: nowrap;
}
.user-details strong { font-size: 12.5px; font-weight: 600; color: var(--text); }
.user-details small { font-size: 11px; color: var(--text-muted); }

.account-menu { position: relative; }
.account-menu > summary { list-style: none; cursor: pointer; display: flex; align-items: center; }
.account-menu > summary::-webkit-details-marker { display: none; }
.avatar, .header-profile-photo {
    width: 34px;
    height: 34px;
    border-radius: var(--radius-sm);
    background: var(--btn-primary-bg);
    color: var(--btn-primary-text);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    font-weight: 700;
    object-fit: cover;
    border: 1px solid var(--border-dark);
}
.header-profile-photo { filter: grayscale(100%); }
.account-dropdown {
    position: absolute;
    right: 0;
    top: calc(100% + 8px);
    min-width: 210px;
    background: var(--surface);
    border: 1px solid var(--border-dark);
    border-radius: var(--radius-md);
    padding: 6px;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.08);
    z-index: 200;
}
.account-dropdown a, .account-dropdown button {
    display: flex;
    align-items: center;
    width: 100%;
    padding: 8px 10px;
    font-size: 13px;
    font-family: var(--font-sans);
    font-weight: 500;
    color: var(--text);
    background: transparent;
    border: 0;
    border-radius: var(--radius-sm);
    text-align: left;
    cursor: pointer;
    text-decoration: none;
}
.account-dropdown a:hover, .account-dropdown button:hover { background: var(--bg-secondary); }
.account-dropdown-divider { height: 1px; background: var(--border); margin: 5px 0; }
.account-dropdown-header {
    padding: 8px 10px 6px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 5px;
}
.account-dropdown-header strong { display: block; font-size: 12.5px; color: var(--text); }
.account-dropdown-header small { font-size: 11px; color: var(--text-muted); }

/* EXECUTIVE BLACK SIDEBAR */
.sidebar {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    width: var(--sidebar-w);
    background: var(--nav-bg);
    color: var(--nav-text);
    border-right: 1px solid var(--nav-border);
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    overflow-x: hidden;
    z-index: 150;
    transition: width 0.2s ease, transform 0.2s ease;
    scrollbar-width: thin;
    scrollbar-color: #333333 #111111;
}
.sidebar::-webkit-scrollbar { width: 6px; }
.sidebar::-webkit-scrollbar-thumb { background: #333333; }
.sidebar-top {
    height: var(--header-h);
    min-height: var(--header-h);
    padding: 0 18px;
    display: flex;
    align-items: center;
    gap: 10px;
    border-bottom: 1px solid var(--nav-border);
}
.sidebar-brand { display: flex; align-items: center; gap: 10px; min-width: 0; overflow: hidden; }
.sidebar-wordmark { display: flex; flex-direction: column; line-height: 1.15; white-space: nowrap; }
.sidebar-wordmark strong { font-size: 12.5px; font-weight: 700; letter-spacing: 0.12em; color: #FFFFFF; }
.sidebar-wordmark small { font-size: 9.5px; letter-spacing: 0.08em; color: var(--nav-muted); text-transform: uppercase; }
.sidebar-scroll { flex: 1; padding: 12px 10px 16px; }
.sidebar-label {
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--nav-muted);
    padding: 4px 10px 8px;
}
.nav-link {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border-radius: var(--radius-sm);
    border-left: 3px solid transparent;
    color: #D4D4D4;
    font-size: 12.75px;
    font-weight: 500;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    text-decoration: none !important;
    transition: background 0.12s ease, color 0.12s ease;
    margin-bottom: 1px;
}
.nav-link svg { width: 15px; height: 15px; min-width: 15px; color: #A3A3A3; }
.nav-link:hover { background: var(--nav-surface); color: #FFFFFF; }
.nav-link:hover svg { color: #FFFFFF; }
.nav-link.active {
    background: var(--nav-surface);
    border-left-color: #FFFFFF;
    color: #FFFFFF;
    font-weight: 600;
}
.nav-link.active svg { color: #FFFFFF; }
.nav-group { margin-top: 8px; border-top: 1px solid var(--nav-border); padding-top: 6px; }
.nav-group > summary {
    list-style: none;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 10px;
    font-size: 10.5px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--nav-muted);
    user-select: none;
    white-space: nowrap;
}
.nav-group > summary::-webkit-details-marker { display: none; }
.nav-group > summary::after { content: "+"; font-size: 13px; font-weight: 400; color: var(--nav-muted); }
.nav-group[open] > summary::after { content: "−"; }
.nav-group > summary:hover { color: #FFFFFF; }
.sidebar-footer { padding: 12px 10px 14px; border-top: 1px solid var(--nav-border); background: var(--nav-bg); }
.sidebar-signout {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    width: 100%;
    padding: 8px 10px;
    background: transparent;
    color: #FFFFFF;
    border: 1px solid #3A3A3A;
    border-radius: var(--radius-sm);
    font-family: var(--font-sans);
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    white-space: nowrap;
}
.sidebar-signout:hover { background: #FFFFFF; color: #111111; border-color: #FFFFFF; }

body.sidebar-collapsed .sidebar { width: var(--sidebar-w-collapsed); }
body.sidebar-collapsed .sidebar-wordmark,
body.sidebar-collapsed .sidebar-label,
body.sidebar-collapsed .nav-group > summary,
body.sidebar-collapsed .nav-link-text,
body.sidebar-collapsed .sidebar-signout-text { display: none; }
body.sidebar-collapsed .nav-group { padding-top: 4px; margin-top: 4px; }
body.sidebar-collapsed .nav-link { justify-content: center; padding: 9px 0; border-left-width: 2px; }
body.sidebar-collapsed .sidebar-top { justify-content: center; padding: 0; }

.overlay { display: none; position: fixed; inset: 0; background: rgba(0, 0, 0, 0.45); z-index: 140; }
.overlay.visible { display: block; }

/* MAIN SHELL */
.main {
    margin-left: var(--sidebar-w);
    padding: calc(var(--header-h) + 24px) 28px 32px;
    min-height: 100vh;
    transition: margin-left 0.2s ease;
    max-width: 1680px;
}
body.sidebar-collapsed .main { margin-left: var(--sidebar-w-collapsed); }
.footer {
    margin-left: var(--sidebar-w);
    padding: 16px 28px 24px;
    border-top: 1px solid var(--border);
    font-size: 11.5px;
    color: var(--text-muted);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    background: var(--bg-secondary);
    transition: margin-left 0.2s ease;
}
body.sidebar-collapsed .footer { margin-left: var(--sidebar-w-collapsed); }
.breadcrumb {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--text-muted);
    margin-bottom: 16px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--border);
}
.breadcrumb a { color: var(--text-secondary); font-weight: 500; }
.breadcrumb a:hover { color: var(--text); }

/* FLASH MESSAGES */
.flash {
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border);
    border-left: 3px solid var(--border-dark);
    border-radius: var(--radius-sm);
    padding: 11px 14px;
    margin-bottom: 16px;
    font-size: 13px;
    font-weight: 500;
}
.flash.error, .flash.danger { border-color: var(--border-dark); border-left-width: 5px; background: var(--bg-secondary); }
.flash.success::before { content: "✓  "; font-weight: 700; }
.flash.error::before, .flash.danger::before { content: "!  "; font-weight: 700; }
.flash.warning::before { content: "▲  "; font-size: 10px; }

/* CARDS & GRIDS */
.card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 20px;
    margin-bottom: 18px;
}
details.card > summary {
    cursor: pointer;
    font-weight: 600;
    font-size: 13.5px;
    color: var(--text);
    list-style: none;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
details.card > summary::-webkit-details-marker { display: none; }
details.card > summary::after {
    content: "Expand";
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-muted);
    padding: 3px 8px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
}
details.card[open] > summary::after { content: "Collapse"; }

.page-heading {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    flex-wrap: wrap;
    gap: 16px;
    margin-bottom: 20px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border);
}
.two-columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.dashboard-grid { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr); gap: 18px; align-items: start; }
.dashboard-stack { display: flex; flex-direction: column; gap: 18px; }
.dashboard-stack > .card { margin-bottom: 0; }
.section-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding-bottom: 12px;
    margin-bottom: 14px;
    border-bottom: 1px solid var(--border);
}
.section-header h2 {
    margin: 0;
    font-size: 13px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}
.section-link { font-size: 12px; font-weight: 500; color: var(--text-secondary); white-space: nowrap; }
.section-link:hover { color: var(--text); }
.empty { text-align: center; padding: 32px 20px; color: var(--text-muted); font-size: 13px; }

/* DASHBOARD KPI & SECTIONS */
.welcome-eyebrow {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: var(--text-muted);
    margin-bottom: 4px;
}
.welcome-meta {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 6px;
    font-size: 12.5px;
    color: var(--text-secondary);
}
.welcome-sep { color: var(--border-strong); }
.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 20px; }
.kpi-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 18px 20px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 112px;
    text-decoration: none !important;
    color: var(--text);
    transition: border-color 0.15s ease, background 0.15s ease;
}
.kpi-card:hover { border-color: var(--border-dark); background: var(--surface-subtle); }
.kpi-card-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.kpi-label {
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--text-secondary);
}
.kpi-icon-box {
    width: 30px;
    height: 30px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--bg-secondary);
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--text);
}
.kpi-icon-box svg { width: 15px; height: 15px; }
.kpi-value {
    font-size: 30px;
    font-weight: 700;
    line-height: 1.1;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
    color: var(--text);
    margin-top: 12px;
}
.kpi-sub { font-size: 11.5px; color: var(--text-muted); margin-top: 4px; }

.action-list { display: flex; flex-direction: column; }
.action-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 11px 6px;
    border-bottom: 1px solid var(--border);
    text-decoration: none !important;
    color: var(--text);
    transition: background 0.12s ease;
}
.action-row:last-child { border-bottom: 0; }
.action-row:hover { background: var(--bg-secondary); }
.action-row-title { font-size: 13px; font-weight: 500; color: var(--text); }
.action-row-sub { font-size: 11.5px; color: var(--text-muted); }
.action-count {
    min-width: 28px;
    height: 24px;
    padding: 0 8px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--border-strong);
    background: var(--bg-secondary);
    color: var(--text);
    font-size: 12px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-variant-numeric: tabular-nums;
}
.action-count.nonzero {
    background: var(--btn-primary-bg);
    color: var(--btn-primary-text);
    border-color: var(--btn-primary-bg);
}

.att-overview-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 14px; }
.att-metric { border: 1px solid var(--border); border-radius: var(--radius-sm); padding: 10px 12px; background: var(--surface-subtle); }
.att-metric-num { font-size: 20px; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--text); line-height: 1.2; }
.att-metric-label { font-size: 10.5px; color: var(--text-secondary); text-transform: uppercase; letter-spacing: 0.04em; margin-top: 2px; }
.mono-bar-wrap { margin-top: 4px; }
.mono-bar-head { display: flex; justify-content: space-between; font-size: 12px; color: var(--text-secondary); margin-bottom: 6px; }
.mono-bar-track { width: 100%; height: 8px; background: var(--bg-secondary); border: 1px solid var(--border); border-radius: 2px; overflow: hidden; }
.mono-bar-fill { height: 100%; background: var(--text); }

.activity { padding: 11px 0; border-bottom: 1px solid var(--border); }
.activity:last-child { border-bottom: 0; padding-bottom: 0; }
.activity:first-child { padding-top: 0; }
.activity strong { display: block; font-size: 13px; font-weight: 600; color: var(--text); margin-bottom: 2px; }
.activity p { font-size: 12.5px; color: var(--text-secondary); margin: 2px 0 4px; }
.activity small { font-size: 11px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.clock { font-size: 26px; font-weight: 700; font-variant-numeric: tabular-nums; letter-spacing: 0.02em; color: var(--text); margin: 6px 0 12px; }

.module-directory-section { margin-top: 22px; }
.dashboard-search { max-width: 320px; width: 100%; }
.module-groups-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.module-group-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 14px 16px;
}
.module-group-title {
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: var(--text-secondary);
    padding-bottom: 8px;
    margin-bottom: 8px;
    border-bottom: 1px solid var(--border);
}
.module-list { display: flex; flex-direction: column; gap: 2px; }
.metro-tile {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 7px 8px;
    border-radius: var(--radius-sm);
    color: var(--text);
    text-decoration: none !important;
    font-size: 13px;
    font-weight: 500;
    transition: background 0.12s ease;
}
.metro-tile:hover { background: var(--bg-secondary); }
.metro-icon {
    width: 24px;
    height: 24px;
    min-width: 24px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--bg-secondary);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--text);
}
.metro-icon svg { width: 13px; height: 13px; }
.metro-icon.green, .metro-icon.pink, .metro-icon.purple, .metro-icon.teal,
.metro-icon.red, .metro-icon.blue, .metro-icon.orange, .metro-icon.yellow, .metro-icon.mono {
    background: var(--bg-secondary) !important;
    color: var(--text) !important;
    border-color: var(--border) !important;
}
.metro-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.metro-arrow { color: var(--text-muted); font-size: 12px; }
.metro-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }

/* BUTTONS */
.btn, button.btn, a.btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    height: 36px;
    padding: 0 14px;
    font-family: var(--font-sans);
    font-size: 12.75px;
    font-weight: 600;
    line-height: 1;
    border-radius: var(--radius-sm);
    border: 1px solid var(--btn-primary-bg);
    background: var(--btn-primary-bg);
    color: var(--btn-primary-text);
    cursor: pointer;
    text-decoration: none !important;
    white-space: nowrap;
    transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
}
.btn:hover, button.btn:hover, a.btn:hover { background: var(--btn-primary-hover); border-color: var(--btn-primary-hover); }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.btn-purple, .btn-green, .btn-blue, .btn-dark {
    background: var(--btn-primary-bg) !important;
    border-color: var(--btn-primary-bg) !important;
    color: var(--btn-primary-text) !important;
}
.btn-purple:hover, .btn-green:hover, .btn-blue:hover, .btn-dark:hover {
    background: var(--btn-primary-hover) !important;
    border-color: var(--btn-primary-hover) !important;
}
.btn-light {
    background: var(--surface) !important;
    color: var(--text) !important;
    border: 1px solid var(--border-dark) !important;
}
.btn-light:hover { background: var(--bg-secondary) !important; }
.btn-red {
    background: var(--surface) !important;
    color: var(--text) !important;
    border: 1px dashed var(--border-dark) !important;
}
.btn-red:hover {
    background: var(--btn-primary-bg) !important;
    color: var(--btn-primary-text) !important;
    border-style: solid !important;
}
.btn-small { height: 29px; padding: 0 10px; font-size: 11.75px; font-weight: 600; }
.btn-block { width: 100%; }

/* FORMS */
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px 16px; margin-bottom: 16px; }
.form-group { display: flex; flex-direction: column; gap: 5px; margin-bottom: 14px; }
.form-grid .form-group { margin-bottom: 0; }
.form-group.full { grid-column: 1 / -1; }
label { font-size: 12px; font-weight: 600; color: var(--text); letter-spacing: 0.01em; }
input[type="text"], input[type="email"], input[type="password"], input[type="number"],
input[type="date"], input[type="time"], input[type="datetime-local"], input[type="search"],
input[type="tel"], input[type="url"], input[type="file"], input:not([type]), select, textarea {
    width: 100%;
    min-height: 36px;
    padding: 7px 11px;
    font-family: var(--font-sans);
    font-size: 13px;
    color: var(--text);
    background: var(--surface);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-sm);
    outline: none;
    transition: border-color 0.14s ease, box-shadow 0.14s ease;
}
input:focus, select:focus, textarea:focus {
    border-color: var(--border-dark);
    box-shadow: 0 0 0 2px rgba(17, 17, 17, 0.08);
}
body.dark input:focus, body.dark select:focus, body.dark textarea:focus {
    box-shadow: 0 0 0 2px rgba(245, 245, 245, 0.18);
}
textarea { min-height: 92px; resize: vertical; }
input[type="checkbox"], input[type="radio"] { width: 16px; height: 16px; accent-color: #111111; cursor: pointer; }
body.dark input[type="checkbox"], body.dark input[type="radio"] { accent-color: #F5F5F5; }
.inline select, .inline input { width: auto; min-width: 170px; }

/* TABLES & PAGINATION */
.toolbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 14px; }
.toolbar h2 { margin: 0; }
.toolbar input { max-width: 280px; }
.table-wrap { width: 100%; overflow-x: auto; border: 1px solid var(--border); border-radius: var(--radius-sm); background: var(--surface); }
table { width: 100%; border-collapse: collapse; font-size: 13px; background: var(--surface); }
thead th {
    background: var(--bg-secondary);
    color: var(--text-secondary);
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    text-align: left;
    padding: 11px 14px;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
}
tbody td { padding: 11px 14px; border-bottom: 1px solid var(--border); color: var(--text); vertical-align: middle; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: var(--surface-subtle); }
.table-pagination {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    padding: 10px 14px;
    border-top: 1px solid var(--border);
    background: var(--surface);
    font-size: 12px;
    color: var(--text-secondary);
}
.table-pagination-controls { display: flex; align-items: center; gap: 6px; }
.pg-btn {
    height: 28px;
    padding: 0 10px;
    font-family: var(--font-sans);
    font-size: 12px;
    font-weight: 500;
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-sm);
    cursor: pointer;
}
.pg-btn:hover:not(:disabled) { background: var(--bg-secondary); border-color: var(--border-dark); }
.pg-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.attendance-table { min-width: 720px; }
.attendance-table td img { width: 120px; height: 82px; object-fit: cover; border-radius: var(--radius-sm); border: 1px solid var(--border); filter: grayscale(20%); }

/* STATUS BADGES (STRICT GRAYSCALE) */
.badge, .sl-wc-status {
    display: inline-flex;
    align-items: center;
    padding: 2px 8px;
    border-radius: var(--radius-sm);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    white-space: nowrap;
    background: var(--bg-secondary);
    color: var(--text);
    border: 1px solid var(--border-strong);
}
.badge.approved, .badge.completed, .badge.resolved, .badge.verified, .badge.closed, .badge.active, .sl-wc-status.done {
    background: var(--btn-primary-bg);
    color: var(--btn-primary-text);
    border-color: var(--btn-primary-bg);
}
.badge.rejected, .badge.expired, .badge.disabled, .badge.cancelled, .badge.missing, .badge.not-submitted {
    background: var(--surface);
    color: var(--text);
    border: 1px dashed var(--border-dark);
}
.badge.pending, .badge.in-progress, .badge.open, .badge.waiting, .badge.draft, .badge.submitted, .sl-wc-status.active {
    background: var(--bg-secondary);
    color: var(--text);
    border: 1px solid var(--border-strong);
}

/* SHARED WIDGETS */
.permission-table th:not(:first-child), .permission-table td:not(:first-child) { text-align: center; }
.saved-document-card, .sl-team-approval {
    background: var(--surface-subtle);
    border: 1px solid var(--border);
    border-radius: var(--radius-md);
    padding: 16px;
    margin: 14px 0;
}
.sl-team-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 10px; }
.sl-team-count { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; padding: 3px 8px; border: 1px solid var(--border-strong); border-radius: var(--radius-sm); background: var(--surface); }
.sl-team-selected { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.sl-team-chip { background: var(--btn-primary-bg); color: var(--btn-primary-text); border: 0; border-radius: var(--radius-sm); padding: 4px 8px; font-size: 11.5px; font-weight: 500; cursor: pointer; }
.sl-team-dropdown > summary { cursor: pointer; display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; border: 1px solid var(--border-strong); border-radius: var(--radius-sm); background: var(--surface); font-weight: 500; list-style: none; }
.sl-team-panel { margin-top: 8px; border: 1px solid var(--border-dark); border-radius: var(--radius-sm); background: var(--surface); padding: 12px; }
.sl-team-list { max-height: 260px; overflow-y: auto; margin: 10px 0; }
.sl-team-list h4 { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.07em; color: var(--text-muted); margin: 10px 0 6px; }
.sl-team-option { display: flex; align-items: center; gap: 10px; padding: 6px 8px; border-radius: var(--radius-sm); cursor: pointer; }
.sl-team-option:hover { background: var(--bg-secondary); }
.sl-team-option small { display: block; color: var(--text-muted); }
.sl-team-footer { display: flex; justify-content: flex-end; gap: 8px; padding-top: 10px; border-top: 1px solid var(--border); }
.sl-include-hr { display: flex; align-items: center; gap: 8px; margin-top: 10px; font-weight: 500; }
.sl-wc-date { white-space: nowrap; font-size: 12px; font-variant-numeric: tabular-nums; }
.sl-wc-date small { display: block; color: var(--text-muted); }
.sl-wc-form { margin-top: 6px; }
.sl-wc-button { height: 24px; padding: 0 8px; font-size: 11px; font-weight: 600; border-radius: var(--radius-sm); border: 1px solid var(--border-dark); background: var(--surface); color: var(--text); cursor: pointer; }
.sl-wc-button:hover { background: var(--btn-primary-bg); color: var(--btn-primary-text); }

/* AUTH SPLIT LAYOUT */
.auth-layout { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr); min-height: 100vh; background: var(--bg); }
.auth-banner { background: #111111; color: #FFFFFF; padding: 56px 64px; display: flex; flex-direction: column; justify-content: space-between; border-right: 1px solid #262626; }
.auth-banner-brand .company-logo { height: 36px; max-width: 220px; }
.auth-banner-brand .auth-wide-logo { height: 74px; max-width: 480px; }
.auth-banner-body { max-width: 460px; }
.auth-banner-eyebrow { font-size: 11px; font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase; color: #A3A3A3; margin-bottom: 14px; }
.auth-banner h1 { color: #FFFFFF; font-size: 38px; font-weight: 700; line-height: 1.15; letter-spacing: -0.025em; margin-bottom: 16px; }
.auth-banner p { color: #C4C4C4; font-size: 14px; line-height: 1.65; }
.auth-banner-footer { font-size: 11.5px; color: #8E8E8E; letter-spacing: 0.04em; padding-top: 20px; border-top: 1px solid #262626; }
.auth-panel { display: flex; align-items: center; justify-content: center; padding: 32px; background: #F5F5F5; }
.auth-box { background: #FFFFFF; color: #111111; padding: 36px; border-radius: var(--radius-md); width: 100%; max-width: 440px; border: 1px solid #E5E5E5; }
.auth-box h1 { color: #111111; font-size: 22px; margin-bottom: 6px; }
.auth-box .muted { color: #555555; }
.mobile-brand { display: none; margin-bottom: 24px; }

/* RESPONSIVE */
@media (max-width: 1200px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .module-groups-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .dashboard-grid { grid-template-columns: 1fr; }
}
@media (max-width: 960px) {
    .sidebar { transform: translateX(-100%); width: var(--sidebar-w) !important; }
    .sidebar.visible { transform: translateX(0); }
    .header { left: 0 !important; padding: 0 16px; }
    .main, .footer { margin-left: 0 !important; }
    .main { padding: calc(var(--header-h) + 18px) 16px 24px; }
    .header-clock, .header-app-meta, .desktop-only { display: none; }
    .two-columns, .form-grid, .att-overview-grid { grid-template-columns: 1fr; }
    .auth-layout { grid-template-columns: 1fr; }
    .auth-banner { display: none; }
    .mobile-brand { display: block; }
}
@media (max-width: 640px) {
    .kpi-grid, .module-groups-grid { grid-template-columns: 1fr; }
    .user-details { display: none; }
    .auth-panel { padding: 16px; }
    .auth-box { padding: 24px; }
    .page-heading { flex-direction: column; align-items: flex-start; }
}
"""


# --- ENTERPRISE BASE LAYOUT, PAGE RENDERER & TABLE HELPERS ---
LAYOUT = """
<!DOCTYPE html>
<html lang="en">

<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} | STAR LINK HRMS</title>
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

{% macro website_brand() %}
{% if website_logo %}
<img class="auth-wide-logo" src="{{ website_logo }}" alt="STAR LINK">
{% else %}
{{ brand() }}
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
<input type="search" placeholder="Search records..."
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
<th>Company Records</th>
</tr>
</thead>
<tbody>

{% for key,label in names.items() %}
{% set perm = current.get(key,{}) %}
{% set supported = supported_actions(key) %}

<tr>
<td><strong>{{ label }}</strong></td>

<td>
<input type="checkbox" name="view_{{ key }}"
data-view {{ 'checked' if perm.get('view') else '' }}
onchange="permissionChange(this)">
</td>

{% for action in ['create','edit','delete'] %}
<td>
{% if action in supported %}
<input type="checkbox" name="{{ action }}_{{ key }}"
data-action data-supported="1"
{{ 'checked' if perm.get(action) else '' }}
{{ '' if perm.get('view') else 'disabled' }}>
{% else %}
<span class="muted" title="Not applicable">—</span>
{% endif %}
</td>
{% endfor %}

<td>
<input type="checkbox" name="scope_{{ key }}"
data-action data-supported="1"
{{ 'checked' if perm.get('scope') else '' }}
{{ '' if perm.get('view') else 'disabled' }}>
</td>

</tr>
{% endfor %}

</tbody>
</table>
</div>

{% endmacro %}


{% if g.user %}

<aside class="sidebar" id="sidebar">

<div class="sidebar-top">
<a class="sidebar-brand" href="{{ url_for('dashboard') }}" style="text-decoration:none" title="Dashboard" aria-label="Go to Dashboard">
{% if logo %}<img class="company-logo sidebar-logo" src="{{ logo }}" alt="STAR LINK">{% endif %}
<span class="sidebar-wordmark">
<strong>STAR LINK</strong>
<small>Enterprise HRMS</small>
</span>
</a>
</div>

<div class="sidebar-scroll">

<div class="sidebar-label">Workspace</div>

<a class="nav-link {{ 'active' if request.endpoint=='dashboard' else '' }}"
href="{{ url_for('dashboard') }}" title="Dashboard">
<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<rect x="3" y="3" width="7" height="7"></rect>
<rect x="14" y="3" width="7" height="7"></rect>
<rect x="14" y="14" width="7" height="7"></rect>
<rect x="3" y="14" width="7" height="7"></rect>
</svg>
<span class="nav-link-text">Dashboard</span>
</a>

{% for group in menu %}
{% set group_ns = namespace(has_active=false) %}
{% for it in group['items'] %}
{% if request.path == it.link %}
{% set group_ns.has_active = true %}
{% endif %}
{% endfor %}

<details class="nav-group" {{ 'open' if group_ns.has_active else '' }}>
<summary>{{ group.name }}</summary>

{% for item in group['items'] %}
<a class="nav-link {{ 'active' if request.path == item.link else '' }}"
href="{{ item.link }}" title="{{ item.label }}">
{{ icon(item.icon) }}
<span class="nav-link-text">{{ item.label }}</span>
</a>
{% endfor %}

</details>
{% endfor %}

</div>

<div class="sidebar-footer">
<form method="post" action="{{ url_for('logout') }}">
{{ token() }}
<button type="submit" class="sidebar-signout" title="Sign Out">
<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
<polyline points="16 17 21 12 16 7"></polyline>
<line x1="21" y1="12" x2="9" y2="12"></line>
</svg>
<span class="sidebar-signout-text">Sign Out</span>
</button>
</form>
</div>

</aside>

<div class="overlay" id="overlay" onclick="closeMenu()"></div>

<header class="header">

<div class="header-left">

<button type="button" class="header-button"
onclick="toggleMenu()"
aria-label="Toggle navigation" title="Toggle navigation">
<svg viewBox="0 0 24 24" aria-hidden="true">
<line x1="3" y1="6" x2="21" y2="6"></line>
<line x1="3" y1="12" x2="21" y2="12"></line>
<line x1="3" y1="18" x2="21" y2="18"></line>
</svg>
</button>

<a class="header-brand" href="{{ url_for('dashboard') }}" title="Dashboard" aria-label="Go to Dashboard">
{{ brand() }}
<span class="header-app-meta">
<span class="header-app-name">STAR LINK</span>
<span class="header-app-sub">HR Management System</span>
</span>
</a>

</div>

<div class="header-right">

<span class="header-clock live-clock" title="UAE Time"></span>

<button type="button" class="header-button desktop-only"
onclick="focusSearch()"
aria-label="Search workspace" title="Search workspace">
<svg viewBox="0 0 24 24" aria-hidden="true">
<circle cx="11" cy="11" r="7"></circle>
<line x1="21" y1="21" x2="16.65" y2="16.65"></line>
</svg>
</button>

{% if not g.user.must_change_password
and request.endpoint not in ['profile_details','first_onboarding','password_settings'] %}

<a class="header-icon-link"
id="sl-notif-bell"
href="{{ url_for('sl_fix_notifications') }}"
data-count-url="{{ url_for('sl_fix_notification_count') }}"
aria-label="Notifications" title="Notifications">
<svg viewBox="0 0 24 24" aria-hidden="true">
<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"></path>
<path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
</svg>
<span class="notif-count-badge" id="sl-notif-badge" hidden>0</span>
</a>

<button
    type="button"
    id="sl-theme-switch"
    class="sl-theme-switch"
    title="{{ 'Switch to Light Mode' if preference.theme=='Dark' else 'Switch to Dark Mode' }}"
    aria-label="{{ 'Switch to Light Mode' if preference.theme=='Dark' else 'Switch to Dark Mode' }}"
    aria-pressed="{{ 'true' if preference.theme=='Dark' else 'false' }}"
    data-url="{{ url_for('sl_save_theme') }}"
    data-csrf="{{ csrf() }}">
    <svg class="sl-moon" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
    </svg>
    <svg class="sl-sun" viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="4"></circle>
        <line x1="12" y1="2" x2="12" y2="4"></line>
        <line x1="12" y1="20" x2="12" y2="22"></line>
        <line x1="4.93" y1="4.93" x2="6.34" y2="6.34"></line>
        <line x1="17.66" y1="17.66" x2="19.07" y2="19.07"></line>
        <line x1="2" y1="12" x2="4" y2="12"></line>
        <line x1="20" y1="12" x2="22" y2="12"></line>
        <line x1="4.93" y1="19.07" x2="6.34" y2="17.66"></line>
        <line x1="17.66" y1="6.34" x2="19.07" y2="4.93"></line>
    </svg>
</button>

{% endif %}

<div class="user-details">
<strong>{{ g.user.name }}</strong>
<small>{{ 'HR Administrator' if admin() else (g.user.designation or 'Employee') }}</small>
</div>

<details class="account-menu">

<summary>
{% if header_photo_available() %}
    <img
        class="avatar header-profile-photo"
        src="{{ url_for('profile_picture', uid=g.user.id) }}"
        alt="Profile picture"
        title="Account menu">
{% else %}
    <div class="avatar">{{ g.user.name[:1]|upper }}</div>
{% endif %}
</summary>

<div class="account-dropdown">
<div class="account-dropdown-header">
<strong>{{ g.user.name }}</strong>
<small>{{ 'HR Administrator' if admin() else (g.user.designation or 'Employee') }} · {{ g.user.department or 'General' }}</small>
</div>

{% if allowed('profile') and not g.user.must_change_password %}
<a href="{{ url_for('profile') }}">My Profile</a>
<a href="{{ url_for('dashboard') }}">Dashboard</a>
{% endif %}

<a href="{{ url_for('password_settings') }}">Change Password</a>

<div class="account-dropdown-divider"></div>

<form method="post" action="{{ url_for('logout') }}">
{{ token() }}
<button type="submit">Sign Out</button>
</form>

</div>
</details>

</div>

</header>

<main class="main">

{% if request.endpoint!='dashboard' %}
<div class="breadcrumb">
<a href="{{ url_for('dashboard') }}">Dashboard</a>
<span>/</span>
<span>{{ title }}</span>
</div>
{% endif %}

{% for category,message in get_flashed_messages(with_categories=true) %}
<div class="flash {{ category }}">{{ message }}</div>
{% endfor %}

<!-- CONTENT -->

</main>

<footer class="footer">
<span>STAR LINK &middot; Enterprise Human Resources Management System</span>
<span>Official UAE Time (GST)</span>
</footer>

{% else %}

<div class="auth-layout">

<section class="auth-banner">

<div class="auth-banner-brand">
{{ website_brand() }}
</div>

<div class="auth-banner-body">
<div class="auth-banner-eyebrow">Enterprise HRMS</div>
<h1>Human Resources &amp;<br>Workforce Administration</h1>
<p>
A centralized enterprise platform for employee records, attendance tracking,
leave administration, approvals, documents, compliance, and reporting.
</p>
</div>

<div class="auth-banner-footer">
STAR LINK &middot; Internal Corporate Portal &middot; Authorized Personnel Only
</div>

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

(() => {
    try {
        if (window.innerWidth > 960 && localStorage.getItem("sl_sidebar_collapsed") === "1") {
            document.body.classList.add("sidebar-collapsed");
        }
    } catch (e) {}
})();

function toggleMenu() {
    if (window.innerWidth <= 960) {
        document.getElementById("sidebar")?.classList.toggle("visible");
        document.getElementById("overlay")?.classList.toggle("visible");
    } else {
        const collapsed = document.body.classList.toggle("sidebar-collapsed");
        try {
            localStorage.setItem("sl_sidebar_collapsed", collapsed ? "1" : "0");
        } catch (e) {}
    }
}

function closeMenu() {
    document.getElementById("sidebar")?.classList.remove("visible");
    document.getElementById("overlay")?.classList.remove("visible");
}

document.addEventListener("keydown", e => {
    if (e.key === "Escape") closeMenu();
});

function searchTable(input) {
    const card = input.closest(".card");
    if (!card) return;
    const value = input.value.toLowerCase().trim();
    const tbody = card.querySelector("tbody");
    if (!tbody) return;
    const rows = Array.from(tbody.querySelectorAll("tr"));
    rows.forEach(tr => {
        const match = !value || tr.innerText.toLowerCase().includes(value);
        tr.dataset.searchHidden = match ? "0" : "1";
        tr.style.display = match ? "" : "none";
    });
    if (card._slPaginate) card._slPaginate(1);
}

function filterTiles(input) {
    const value = input.value.toLowerCase().trim();
    document.querySelectorAll(".module-group-card").forEach(group => {
        let anyVisible = false;
        group.querySelectorAll(".metro-tile").forEach(tile => {
            const match = !value || tile.innerText.toLowerCase().includes(value);
            tile.style.display = match ? "" : "none";
            if (match) anyVisible = true;
        });
        group.style.display = anyVisible ? "" : "none";
    });
    document.querySelectorAll(".metro-grid .metro-tile").forEach(tile => {
        tile.style.display = (!value || tile.innerText.toLowerCase().includes(value)) ? "" : "none";
    });
}

function focusSearch() {
    const input = document.getElementById("dashboardSearch");
    if (input) {
        input.scrollIntoView({ behavior: "smooth", block: "center" });
        input.focus();
    } else {
        window.location.href = {{ url_for('dashboard')|tojson }} + "#dashboardSearch";
    }
}

function permissionChange(input) {
    const tr = input.closest("tr");
    const view = tr.querySelector("[data-view]");
    tr.querySelectorAll("[data-action]").forEach(box => {
        if (box.dataset.supported !== "1") return;
        box.disabled = !view.checked;
        if (!view.checked) box.checked = false;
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

// Lightweight client-side table pagination (15 rows/page when > 15 rows)
(() => {
    const PAGE_SIZE = 15;
    document.querySelectorAll(".card").forEach(card => {
        const wrap = card.querySelector(".table-wrap");
        const table = wrap ? wrap.querySelector("table") : null;
        const tbody = table ? table.querySelector("tbody") : null;
        if (!tbody || table.classList.contains("permission-table") || table.classList.contains("mx-table")) return;

        const allRows = Array.from(tbody.querySelectorAll("tr"));
        if (allRows.length <= PAGE_SIZE) return;

        const bar = document.createElement("div");
        bar.className = "table-pagination";
        wrap.appendChild(bar);

        function render(pageNum) {
            const visible = allRows.filter(tr => tr.dataset.searchHidden !== "1");
            const totalPages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
            const current = Math.min(Math.max(1, pageNum), totalPages);
            const start = (current - 1) * PAGE_SIZE;
            const end = start + PAGE_SIZE;

            allRows.forEach(tr => tr.style.display = "none");
            visible.slice(start, end).forEach(tr => tr.style.display = "");

            const showingFrom = visible.length ? start + 1 : 0;
            const showingTo = Math.min(end, visible.length);

            bar.innerHTML = "";
            const info = document.createElement("span");
            info.textContent = `Showing ${showingFrom}–${showingTo} of ${visible.length}`;
            bar.appendChild(info);

            const controls = document.createElement("div");
            controls.className = "table-pagination-controls";

            const prev = document.createElement("button");
            prev.type = "button";
            prev.className = "pg-btn";
            prev.textContent = "Previous";
            prev.disabled = current <= 1;
            prev.onclick = () => render(current - 1);

            const label = document.createElement("span");
            label.style.padding = "0 6px";
            label.textContent = `Page ${current} of ${totalPages}`;

            const next = document.createElement("button");
            next.type = "button";
            next.className = "pg-btn";
            next.textContent = "Next";
            next.disabled = current >= totalPages;
            next.onclick = () => render(current + 1);

            controls.appendChild(prev);
            controls.appendChild(label);
            controls.appendChild(next);
            bar.appendChild(controls);
        }

        card._slPaginate = render;
        render(1);
    });
})();

// Notification bell unread count fetch
(() => {
    const bell = document.getElementById("sl-notif-bell");
    const badge = document.getElementById("sl-notif-badge");
    if (!bell || !badge) return;
    fetch(bell.dataset.countUrl, { credentials: "same-origin" })
        .then(r => r.ok ? r.json() : null)
        .then(data => {
            const count = data && typeof data.count === "number" ? data.count : 0;
            if (count > 0) {
                badge.textContent = count > 99 ? "99+" : String(count);
                badge.hidden = false;
            }
        })
        .catch(() => {});
})();

// Theme switch (strictly monochrome Light / Dark)
(() => {
    const button = document.getElementById("sl-theme-switch");
    if (!button) return;

    button.addEventListener("click", async () => {
        const currentDark = document.body.classList.contains("dark");
        const nextTheme = currentDark ? "Light" : "Dark";
        button.disabled = true;

        try {
            const data = new URLSearchParams({
                csrf: button.dataset.csrf,
                theme: nextTheme
            });

            const response = await fetch(button.dataset.url, {
                method: "POST",
                headers: {
                    "Content-Type": "application/x-www-form-urlencoded",
                    "X-Requested-With": "XMLHttpRequest"
                },
                body: data
            });

            if (!response.ok) throw new Error("Theme update failed");

            document.body.classList.remove("light", "dark", "soft", "contrast");
            document.body.classList.add(nextTheme.toLowerCase());
            button.setAttribute("aria-pressed", nextTheme === "Dark" ? "true" : "false");
            const label = nextTheme === "Dark" ? "Switch to Light Mode" : "Switch to Dark Mode";
            button.title = label;
            button.setAttribute("aria-label", label);
        } catch (error) {
            window.alert("Theme could not be saved. Please refresh the page and try again.");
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
        website_logo=WEBSITE_LOGO,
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
