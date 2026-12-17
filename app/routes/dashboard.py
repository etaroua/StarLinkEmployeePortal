from flask import g, url_for

from app import app
from app.core.database import count, rows
from app.core.decorators import login_required
from app.core.permissions import admin, allowed
from app.core.ui import dashboard_tiles, page, prefs
from app.core.utils import now, today
from app.repositories.attendance_repository import current_attendance


# --- DASHBOARD STATISTICS (app.py L4384-L4466) ---
def dashboard_statistics():

    if admin():

        return [

            {
                "label": "Employees",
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
                "label": "Approvals",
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
                        background:#17191d;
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


# --- DASHBOARD ROUTE (app.py L5002-L5157) ---
def dashboard():

    tiles = dashboard_tiles()

    news = rows("""
        SELECT * FROM announcements
        ORDER BY id DESC LIMIT 4
    """) if allowed("announcements") else []

    return page("Main Menu", """

    <div class="page-heading">

    <div class="dashboard-welcome">

    <h1>Welcome, {{ g.user.name }}</h1>

    <div class="muted">
    {{ 'Human Resources & Workforce Control Center'
    if admin() else 'Your Employee Workspace' }}
    </div>

    <p class="muted">{{ current_date }}</p>

    </div>

    {% if admin() %}

    <div class="inline">

    <a class="btn" href="{{ url_for('add_employee') }}">
    + Add Employee
    </a>

    <a class="btn btn-purple"
    href="{{ url_for('permissions') }}">
    Manage Permissions
    </a>

    </div>

    {% endif %}

    </div>

    {% if tiles %}

    <div class="dashboard-search">
    <input id="dashboardSearch"
    placeholder="Search your workspace..."
    oninput="filterTiles(this)">
    </div>

    <div class="metro-grid">

    {% for tile in tiles[:7] %}

    <a class="metro-tile" href="{{ tile.link }}">
    <div class="metro-icon {{ tile.color }}">
    {{ icon(tile.icon) }}
    </div>
    <div class="metro-title">{{ tile.label }}</div>
    </a>

    {% endfor %}

    {% if statistics %}

    <div class="metro-wide">

    <h2>
    {{ 'Company Overview' if admin() else 'My Workspace' }}
    </h2>

    <div class="workspace-stats">

    {% for item in statistics %}

    <a class="workspace-stat" href="{{ item.link }}">
    {{ icon(item.icon) }}
    <div class="workspace-stat-number">{{ item.value }}</div>
    <div class="workspace-stat-label">{{ item.label }}</div>
    </a>

    {% endfor %}

    </div>

    </div>

    {% endif %}

    {% for tile in tiles[7:] %}

    <a class="metro-tile" href="{{ tile.link }}">
    <div class="metro-icon {{ tile.color }}">
    {{ icon(tile.icon) }}
    </div>
    <div class="metro-title">{{ tile.label }}</div>
    </a>

    {% endfor %}

    </div>

    {% else %}

    <div class="card empty">
    <h2>Your account has been approved</h2>
    <p>HR has not assigned any portal permissions yet.</p>
    <p>Please contact Human Resources for access.</p>
    </div>

    {% endif %}

    <br><br>

    <div class="two-columns">

    """ + ATTENDANCE_CARD + """

    {% if allowed('announcements') %}

    <div class="card">

    <h2>Company Announcements</h2>

    {% for item in news %}

    <div class="activity">
    <strong>{{ item.title }}</strong>
    <p class="prewrap">{{ item.message }}</p>
    <small class="muted">{{ item.created_at }}</small>
    </div>

    {% else %}
    <p class="muted">No announcements yet.</p>
    {% endfor %}

    <a href="{{ url_for('communication') }}">
    View all announcements
    </a>

    </div>

    {% endif %}

    </div>

    """,
        tiles=tiles,
        statistics=dashboard_statistics(),
        current=current_attendance(),
        news=news,
        current_date=now().strftime(prefs()["date_format"])
    )
