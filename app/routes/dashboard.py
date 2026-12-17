from flask import g, url_for

from app import app
from app.core.database import count, rows
from app.core.decorators import login_required
from app.core.permissions import admin, allowed
from app.core.ui import dashboard_tiles, page, prefs, visible_menu
from datetime import timedelta
from app.core.utils import now, today
from app.repositories.attendance_repository import current_attendance


# --- DASHBOARD STATISTICS (app.py L4384-L4466) ---
def dashboard_statistics():

    if admin():

        return [

            {
                "label": "Total Employees",
                "value": count("""
                    SELECT COUNT(*) FROM users
                    WHERE role='Employee'
                    AND status='Approved'
                """),
                "icon": "users",
                "link": url_for("workforce")
            },

            {
                "label": "Present Today",
                "value": count("""
                    SELECT COUNT(*) FROM attendance a
                    JOIN users u ON u.id=a.user_id
                    WHERE attendance_date=?
                    AND u.role='Employee'
                    AND u.status='Approved'
                """, (today(),)),
                "icon": "clock",
                "link": url_for("module_page", module="attendance")
            },

            {
                "label": "Pending Approvals",
                "value": count("""
                    SELECT COUNT(*) FROM users
                    WHERE status='Pending'
                """) + count("""
                    SELECT COUNT(*) FROM leaves
                    WHERE status='Pending'
                """) + count("""
                    SELECT COUNT(*) FROM employee_records
                    WHERE status='Pending'
                """) + count("""
                    SELECT COUNT(*) FROM documents
                    WHERE status='Pending'
                """),
                "icon": "check",
                "link": url_for("approvals")
            },

            {
                "label": "Open Tickets",
                "value": count("""
                    SELECT COUNT(*) FROM tickets
                    WHERE status NOT IN ('Resolved','Rejected')
                """),
                "icon": "alert",
                "link": url_for("ticket_status")
            }

        ]

    result = []

    for module, label, table, icon in [
        ("documents", "My Documents", "documents", "file"),
        ("tasks", "My Tasks", "tasks", "tasks"),
        ("leaves", "Vacations", "leaves", "calendar"),
        ("tickets", "My Tickets", "tickets", "ticket")
    ]:

        if allowed(module):

            result.append({
                "label": label,
                "value": count(
                    f"SELECT COUNT(*) FROM {table} WHERE user_id=?",
                    (g.user["id"],)
                ),
                "icon": icon,
                "link": url_for("module_page", module=module)
            })

    return result


# --- ATTENDANCE CARD TEMPLATE (app.py L4469-L4986) ---
ATTENDANCE_CARD = """
{% if allowed('attendance') %}

<div class="card">

    <h2>Daily Attendance</h2>

    <div class="muted">
        Official UAE Time
    </div>

    <div class="clock live-clock"></div>

    {% if current %}

        <p>
            Check-in: {{ current.check_in }}
        </p>

        {% if current.check_out %}

            <p>
                Check-out: {{ current.check_out }}
            </p>

            {{ badge('Completed') }}

        {% endif %}

    {% endif %}

    {% if allowed('attendance','create') and (not current or not current.check_out) %}

        {% set direction = 'out' if current else 'in' %}

        <p>
            Take a new picture of your office or work site
            to complete your attendance.
            Do not photograph confidential material
            or other people.
        </p>

        <form
            method="post"
            action="{{ url_for('mark_attendance') }}"
            class="attendance-camera"
            data-challenge-url="{{ url_for('attendance_camera_challenge') }}"
        >

            {{ token() }}

            <input
                type="hidden"
                name="action"
                value="{{ direction }}"
            >

            <input
                type="hidden"
                name="camera_token"
            >

            <input
                type="hidden"
                name="camera_photo"
            >

            <div
                class="camera-preview"
                hidden
                style="
                    max-width:520px;
                    margin:12px 0;
                "
            >

                <video
                    autoplay
                    muted
                    playsinline
                    style="
                        width:100%;
                        border-radius:10px;
                        background:#111111;
                    "
                    hidden
                ></video>

                <img
                    alt="Captured work location"
                    style="
                        width:100%;
                        border-radius:10px;
                    "
                    hidden
                >

                <canvas hidden></canvas>

            </div>

            <p
                class="camera-message muted"
                role="status"
                aria-live="polite"
            >
                Camera access is required.
                Gallery and file selection are not available.
            </p>

            <div class="inline">

                <button
                    type="button"
                    class="btn btn-purple camera-open"
                >
                    Open Camera -
                    Check {{ 'Out' if current else 'In' }}
                </button>

                <button
                    type="button"
                    class="btn camera-capture"
                    disabled
                    hidden
                >
                    Take Photo
                </button>

                <button
                    type="button"
                    class="btn btn-light camera-cancel"
                    hidden
                >
                    Cancel
                </button>

                <button
                    type="submit"
                    class="btn {{ 'btn-red' if current else '' }} camera-submit"
                    disabled
                    hidden
                >
                    Confirm Check
                    {{ 'Out' if current else 'In' }}
                </button>

            </div>

            <noscript>
                <p>
                    JavaScript is required to use
                    the attendance camera.
                </p>
            </noscript>

        </form>

        <script>

        (() => {

            const form =
                document.currentScript.previousElementSibling;

            const video =
                form.querySelector('video');

            const image =
                form.querySelector('img');

            const canvas =
                form.querySelector('canvas');

            const preview =
                form.querySelector('.camera-preview');

            const message =
                form.querySelector('.camera-message');

            const open =
                form.querySelector('.camera-open');

            const capture =
                form.querySelector('.camera-capture');

            const cancel =
                form.querySelector('.camera-cancel');

            const submit =
                form.querySelector('.camera-submit');

            const photo =
                form.elements.namedItem('camera_photo');

            const challenge =
                form.elements.namedItem('camera_token');

            let stream = null;
            let attempt = 0;
            let expires = 0;

            // STOP CAMERA

            function stop() {

                if (stream) {

                    stream.getTracks().forEach(
                        track => track.stop()
                    );

                }

                stream = null;
                video.srcObject = null;

            }


            // RESET CAMERA

            function reset(text) {

                attempt++;

                stop();

                photo.value = '';
                challenge.value = '';

                expires = 0;

                image.removeAttribute('src');

                preview.hidden = true;
                video.hidden = true;
                image.hidden = true;

                capture.hidden = true;
                capture.disabled = true;

                submit.hidden = true;
                submit.disabled = true;

                cancel.hidden = true;

                open.disabled = false;

                open.textContent = 'Open Camera';

                message.textContent = text;

            }


            // OPEN DIRECT DEVICE CAMERA

            open.addEventListener('click', async () => {

                reset('Requesting camera access...');

                const id = attempt;

                open.disabled = true;
                cancel.hidden = false;

                try {

                    if (
                        !window.isSecureContext ||
                        !navigator.mediaDevices?.getUserMedia
                    ) {

                        throw new Error(
                            'Use HTTPS or localhost in a browser with camera access.'
                        );

                    }

                    const camera =
                        await navigator.mediaDevices.getUserMedia({

                            video: {

                                facingMode: {
                                    ideal: 'environment'
                                },

                                width: {
                                    ideal: 1280
                                },

                                height: {
                                    ideal: 960
                                }

                            },

                            audio: false

                        });

                    if (id !== attempt) {

                        camera.getTracks().forEach(
                            t => t.stop()
                        );

                        return;

                    }

                    stream = camera;

                    video.srcObject = stream;

                    preview.hidden = false;
                    video.hidden = false;

                    await video.play();

                    const body = new URLSearchParams({

                        csrf:
                            form.elements.namedItem('csrf').value,

                        action:
                            form.elements.namedItem('action').value

                    });

                    const response = await fetch(
                        form.dataset.challengeUrl,
                        {
                            method: 'POST',
                            body,
                            credentials: 'same-origin'
                        }
                    );

                    if (!response.ok) {

                        throw new Error(
                            'Could not start attendance. Refresh and try again.'
                        );

                    }

                    const data = await response.json();

                    if (id !== attempt) {
                        return;
                    }

                    challenge.value = data.token;

                    expires = Date.now() + 115000;

                    capture.hidden = false;
                    capture.disabled = false;

                    message.textContent =
                        'Point the camera at your office or work site, then take a photo.';

                } catch (error) {

                    if (id === attempt) {

                        reset(
                            'Camera unavailable or permission denied. ' +
                            'Allow camera access and try again. ' +
                            (error.message || '')
                        );

                    }

                }

            });


            // CAPTURE INSTANT PHOTOGRAPH

            capture.addEventListener('click', () => {

                if (
                    !stream ||
                    !video.videoWidth ||
                    video.readyState < 2 ||
                    Date.now() >= expires
                ) {

                    reset(
                        'Camera session expired or not ready. Open the camera again.'
                    );

                    return;

                }

                const scale = Math.min(
                    1,
                    1280 / Math.max(
                        video.videoWidth,
                        video.videoHeight
                    )
                );

                canvas.width = Math.max(
                    1,
                    Math.round(video.videoWidth * scale)
                );

                canvas.height = Math.max(
                    1,
                    Math.round(video.videoHeight * scale)
                );

                canvas.getContext('2d').drawImage(
                    video,
                    0,
                    0,
                    canvas.width,
                    canvas.height
                );

                photo.value = canvas.toDataURL(
                    'image/jpeg',
                    0.7
                );

                image.src = photo.value;

                image.hidden = false;
                video.hidden = true;

                stop();

                capture.disabled = true;
                capture.hidden = true;

                submit.hidden = false;
                submit.disabled = false;

                open.disabled = false;

                open.textContent = 'Retake Photo';

                message.textContent =
                    'Check the photo and confirm attendance before the camera session expires.';

            });


            // CANCEL ATTENDANCE

            cancel.addEventListener('click', () => {

                reset(
                    'Camera closed. No attendance was recorded.'
                );

            });


            // PHOTO VALIDATION BEFORE SUBMISSION

            form.addEventListener('submit', event => {

                if (
                    !photo.value ||
                    !challenge.value ||
                    Date.now() >= expires
                ) {

                    event.preventDefault();

                    reset(
                        'A fresh camera photo is required. Open the camera again.'
                    );

                } else {

                    submit.disabled = true;
                    open.disabled = true;
                    cancel.disabled = true;

                    message.textContent =
                        'Saving attendance...';

                }

            });


            // RELEASE CAMERA WHEN LEAVING PAGE

            window.addEventListener('pagehide', () => {

                reset('Open the camera again.');

            });

        })();

        </script>

    {% elif not current %}

        <p>No attendance recorded today.</p>

    {% endif %}

</div>

{% endif %}
"""


# --- DASHBOARD ROUTE (Enterprise Monochrome HRMS Layout) ---
@app.route("/dashboard")
@login_required
def dashboard():

    is_admin = admin()
    today_str = today()
    horizon_str = (now().date() + timedelta(days=30)).isoformat()

    module_groups = visible_menu()
    tiles = dashboard_tiles()
    statistics = dashboard_statistics()

    news = rows("""
        SELECT * FROM announcements
        ORDER BY id DESC LIMIT 4
    """) if allowed("announcements") else []

    # Pending Actions (live counts)
    if is_admin:
        pending_actions = [
            {
                "label": "Employee Registrations",
                "sub": "Awaiting HR approval",
                "count": count("SELECT COUNT(*) FROM users WHERE status='Pending'"),
                "link": url_for("approvals"),
            },
            {
                "label": "Leave & Vacation Requests",
                "sub": "Pending review",
                "count": count("SELECT COUNT(*) FROM leaves WHERE status='Pending'"),
                "link": url_for("module_page", module="leaves"),
            },
            {
                "label": "Employee Record Approvals",
                "sub": "Pending workflow items",
                "count": count("SELECT COUNT(*) FROM employee_records WHERE status='Pending'"),
                "link": url_for("approvals"),
            },
            {
                "label": "Document Reviews",
                "sub": "Submitted documents awaiting verification",
                "count": count("SELECT COUNT(*) FROM documents WHERE status='Pending'"),
                "link": url_for("module_page", module="documents"),
            },
            {
                "label": "Open Support Tickets",
                "sub": "Unresolved employee tickets",
                "count": count("SELECT COUNT(*) FROM tickets WHERE status NOT IN ('Resolved','Rejected')"),
                "link": url_for("ticket_status"),
            },
        ]
    else:
        pending_actions = []
        if allowed("leaves"):
            pending_actions.append({
                "label": "My Pending Leave Requests",
                "sub": "Awaiting approval",
                "count": count("SELECT COUNT(*) FROM leaves WHERE user_id=? AND status='Pending'", (g.user["id"],)),
                "link": url_for("module_page", module="leaves"),
            })
        if allowed("tasks"):
            pending_actions.append({
                "label": "My Open Tasks",
                "sub": "Pending or in progress",
                "count": count("SELECT COUNT(*) FROM tasks WHERE user_id=? AND status IN ('Pending','In Progress')", (g.user["id"],)),
                "link": url_for("module_page", module="tasks"),
            })
        if allowed("tickets"):
            pending_actions.append({
                "label": "My Open Tickets",
                "sub": "Awaiting resolution",
                "count": count("SELECT COUNT(*) FROM tickets WHERE user_id=? AND status NOT IN ('Resolved','Rejected')", (g.user["id"],)),
                "link": url_for("module_page", module="tickets"),
            })

    # Attendance Overview (Admin workforce snapshot)
    attendance_overview = None
    if is_admin:
        total_staff = count("SELECT COUNT(*) FROM users WHERE role='Employee' AND status='Approved'")
        present_today = count("""
            SELECT COUNT(*) FROM attendance a
            JOIN users u ON u.id=a.user_id
            WHERE a.attendance_date=? AND u.role='Employee' AND u.status='Approved'
        """, (today_str,))
        checked_out = count("""
            SELECT COUNT(*) FROM attendance a
            JOIN users u ON u.id=a.user_id
            WHERE a.attendance_date=? AND a.check_out IS NOT NULL AND a.check_out != ''
            AND u.role='Employee' AND u.status='Approved'
        """, (today_str,))
        active_now = max(0, present_today - checked_out)
        not_checked_in = max(0, total_staff - present_today)
        rate = int(round((present_today / total_staff) * 100)) if total_staff else 0
        attendance_overview = {
            "total": total_staff,
            "present": present_today,
            "active": active_now,
            "checked_out": checked_out,
            "absent": not_checked_in,
            "rate": rate,
        }

    # Recent Activities (audit_logs)
    if is_admin:
        recent_activities = rows("""
            SELECT a.action, a.created_at, u.name AS actor_name
            FROM audit_logs a
            LEFT JOIN users u ON u.id=a.user_id
            ORDER BY a.id DESC LIMIT 6
        """)
    else:
        recent_activities = rows("""
            SELECT a.action, a.created_at, u.name AS actor_name
            FROM audit_logs a
            LEFT JOIN users u ON u.id=a.user_id
            WHERE a.user_id=?
            ORDER BY a.id DESC LIMIT 6
        """, (g.user["id"],))

    # Upcoming Events (upcoming approved leaves + expiring documents within 30 days)
    upcoming_events = []
    if is_admin or allowed("leaves"):
        if is_admin:
            leave_rows = rows("""
                SELECT l.leave_type, l.start_date, l.end_date, u.name AS employee_name
                FROM leaves l
                JOIN users u ON u.id=l.user_id
                WHERE l.status='Approved' AND l.end_date >= ? AND l.start_date <= ?
                ORDER BY l.start_date ASC LIMIT 4
            """, (today_str, horizon_str))
        else:
            leave_rows = rows("""
                SELECT l.leave_type, l.start_date, l.end_date, u.name AS employee_name
                FROM leaves l
                JOIN users u ON u.id=l.user_id
                WHERE l.user_id=? AND l.status='Approved' AND l.end_date >= ? AND l.start_date <= ?
                ORDER BY l.start_date ASC LIMIT 4
            """, (g.user["id"], today_str, horizon_str))
        for item in leave_rows:
            upcoming_events.append({
                "title": f"{item['employee_name']} — {item['leave_type']}",
                "detail": f"Approved leave ({item['start_date']} to {item['end_date']})",
                "date": item["start_date"],
            })

    if is_admin or allowed("documents"):
        if is_admin:
            doc_rows = rows("""
                SELECT d.category, d.expiry_date, u.name AS employee_name
                FROM documents d
                JOIN users u ON u.id=d.user_id
                WHERE d.expiry_date IS NOT NULL AND d.expiry_date != ''
                AND d.expiry_date >= ? AND d.expiry_date <= ?
                ORDER BY d.expiry_date ASC LIMIT 4
            """, (today_str, horizon_str))
        else:
            doc_rows = rows("""
                SELECT d.category, d.expiry_date, u.name AS employee_name
                FROM documents d
                JOIN users u ON u.id=d.user_id
                WHERE d.user_id=? AND d.expiry_date IS NOT NULL AND d.expiry_date != ''
                AND d.expiry_date >= ? AND d.expiry_date <= ?
                ORDER BY d.expiry_date ASC LIMIT 4
            """, (g.user["id"], today_str, horizon_str))
        for item in doc_rows:
            upcoming_events.append({
                "title": f"{item['category']} Expiry — {item['employee_name']}",
                "detail": "Document renewal required within 30 days",
                "date": item["expiry_date"],
            })

    upcoming_events.sort(key=lambda e: e["date"])
    upcoming_events = upcoming_events[:6]

    return page("Dashboard", """

    <!-- 1. WELCOME SECTION -->
    <div class="page-heading">
        <div>
            <div class="welcome-eyebrow">
                {{ 'HR Administration Portal' if admin() else 'Employee Self-Service Portal' }}
            </div>
            <h1>Welcome, {{ g.user.name }}</h1>
            <div class="welcome-meta">
                <span>{{ 'HR Administrator' if admin() else (g.user.designation or 'Employee') }}</span>
                <span class="welcome-sep">&middot;</span>
                <span>{{ g.user.department or 'General' }}</span>
                <span class="welcome-sep">&middot;</span>
                <span>{{ current_date }}</span>
            </div>
        </div>

        {% if admin() %}
        <div class="inline">
            <a class="btn" href="{{ url_for('add_employee') }}">+ Add Employee</a>
            <a class="btn btn-light" href="{{ url_for('permissions') }}">Manage Permissions</a>
        </div>
        {% endif %}
    </div>

    <!-- 2. STRUCTURED APPLICATION MODULES DIRECTORY (TOP PRIORITY) -->
    <section class="module-directory-section" style="margin-top:0;margin-bottom:22px">
        <div class="toolbar">
            <div>
                <h2 style="text-transform:uppercase;letter-spacing:0.06em;font-size:13px">Application Modules</h2>
                <p class="muted" style="margin:2px 0 0">Organized corporate portal directory.</p>
            </div>
            <div class="dashboard-search">
                <input id="dashboardSearch" type="search" placeholder="Search modules..." oninput="filterTiles(this)">
            </div>
        </div>

        {% if module_groups %}
        <div class="module-groups-grid">
            {% for group in module_groups %}
            <div class="module-group-card">
                <div class="module-group-title">{{ group.name }}</div>
                <div class="module-list">
                    {% for item in group['items'] %}
                    <a class="metro-tile" href="{{ item.link }}">
                        <span class="metro-icon mono">{{ icon(item.icon) }}</span>
                        <span class="metro-title">{{ item.label }}</span>
                        <span class="metro-arrow">&rsaquo;</span>
                    </a>
                    {% endfor %}
                </div>
            </div>
            {% endfor %}
        </div>
        {% else %}
        <div class="card empty">
            <h2>Your account has been approved</h2>
            <p>HR has not assigned any portal permissions yet. Please contact Human Resources for access.</p>
        </div>
        {% endif %}
    </section>


    <!-- 3. QUICK STATISTICS KPI CARDS -->
    {% if statistics %}
    <div class="kpi-grid">
        {% for item in statistics %}
        <a class="kpi-card" href="{{ item.link }}">
            <div class="kpi-card-top">
                <span class="kpi-label">{{ item.label }}</span>
                <span class="kpi-icon-box">{{ icon(item.icon) }}</span>
            </div>
            <div class="kpi-value">{{ item.value }}</div>
            <div class="kpi-sub">View details &rarr;</div>
        </a>
        {% endfor %}
    </div>
    {% endif %}

    <!-- 4. OPERATIONAL OVERVIEW GRID -->
    <div class="dashboard-grid">

        <div class="dashboard-stack">

            <!-- Pending Actions -->
            <section class="card">
                <div class="section-header">
                    <h2>Pending Actions</h2>
                    {% if admin() %}
                    <a class="section-link" href="{{ url_for('approvals') }}">Open Approvals &rarr;</a>
                    {% endif %}
                </div>
                {% if pending_actions %}
                <div class="action-list">
                    {% for row_item in pending_actions %}
                    <a class="action-row" href="{{ row_item.link }}">
                        <div>
                            <div class="action-row-title">{{ row_item.label }}</div>
                            <div class="action-row-sub">{{ row_item.sub }}</div>
                        </div>
                        <span class="action-count {{ 'nonzero' if row_item.count > 0 else '' }}">
                            {{ row_item.count }}
                        </span>
                    </a>
                    {% endfor %}
                </div>
                {% else %}
                <p class="muted" style="margin:0">No pending actions assigned.</p>
                {% endif %}
            </section>

            <!-- Attendance Overview (Admin Workforce Summary) -->
            {% if attendance_overview is not none %}
            <section class="card">
                <div class="section-header">
                    <h2>Attendance Overview</h2>
                    <a class="section-link" href="{{ url_for('module_page', module='attendance') }}">Full Log &rarr;</a>
                </div>
                <div class="att-overview-grid">
                    <div class="att-metric">
                        <div class="att-metric-num">{{ attendance_overview.present }}</div>
                        <div class="att-metric-label">Present</div>
                    </div>
                    <div class="att-metric">
                        <div class="att-metric-num">{{ attendance_overview.active }}</div>
                        <div class="att-metric-label">Active Now</div>
                    </div>
                    <div class="att-metric">
                        <div class="att-metric-num">{{ attendance_overview.checked_out }}</div>
                        <div class="att-metric-label">Checked Out</div>
                    </div>
                    <div class="att-metric">
                        <div class="att-metric-num">{{ attendance_overview.absent }}</div>
                        <div class="att-metric-label">Not Checked In</div>
                    </div>
                </div>
                <div class="mono-bar-wrap">
                    <div class="mono-bar-head">
                        <span>Daily Attendance Rate</span>
                        <strong>{{ attendance_overview.rate }}% ({{ attendance_overview.present }} / {{ attendance_overview.total }})</strong>
                    </div>
                    <div class="mono-bar-track">
                        <div class="mono-bar-fill" style="width: {{ attendance_overview.rate }}%"></div>
                    </div>
                </div>
            </section>
            {% endif %}

            <!-- Existing Daily Attendance Check-in / Check-out Module -->
            """ + ATTENDANCE_CARD + """

        </div>

        <div class="dashboard-stack">

            <!-- Company Announcements -->
            {% if allowed('announcements') %}
            <section class="card">
                <div class="section-header">
                    <h2>Company Announcements</h2>
                    <a class="section-link" href="{{ url_for('communication') }}">View All &rarr;</a>
                </div>
                {% for item in news %}
                <div class="activity">
                    <strong>{{ item.title }}</strong>
                    <p class="prewrap">{{ item.message }}</p>
                    <small>{{ item.created_at }}</small>
                </div>
                {% else %}
                <p class="muted" style="margin:0">No announcements published.</p>
                {% endfor %}
            </section>
            {% endif %}

            <!-- Upcoming Events -->
            <section class="card">
                <div class="section-header">
                    <h2>Upcoming Events</h2>
                    <span class="muted" style="font-size:11px;text-transform:uppercase;letter-spacing:0.05em">Next 30 Days</span>
                </div>
                {% for event in upcoming_events %}
                <div class="activity">
                    <strong>{{ event.title }}</strong>
                    <p>{{ event.detail }}</p>
                    <small>{{ event.date }}</small>
                </div>
                {% else %}
                <p class="muted" style="margin:0">No upcoming leaves or document renewals in the next 30 days.</p>
                {% endfor %}
            </section>

            <!-- Recent Activities -->
            <section class="card">
                <div class="section-header">
                    <h2>Recent Activities</h2>
                    {% if admin() %}
                    <a class="section-link" href="{{ url_for('audit_trail') }}">Audit Trail &rarr;</a>
                    {% endif %}
                </div>
                {% for log in recent_activities %}
                <div class="activity">
                    <strong>{{ log.action }}</strong>
                    <small>{{ log.actor_name or 'System' }} &middot; {{ log.created_at }}</small>
                </div>
                {% else %}
                <p class="muted" style="margin:0">No recent activity recorded.</p>
                {% endfor %}
            </section>

        </div>

    </div>

    """,
        tiles=tiles,
        module_groups=module_groups,
        statistics=statistics,
        pending_actions=pending_actions,
        attendance_overview=attendance_overview,
        recent_activities=recent_activities,
        upcoming_events=upcoming_events,
        current=current_attendance(),
        news=news,
        current_date=now().strftime(prefs()["date_format"])
    )
