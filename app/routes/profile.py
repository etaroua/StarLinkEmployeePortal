import io

from flask import Response, abort, flash, g, redirect, request, url_for
from PIL import Image, ImageOps

from app import app
from app.core.database import row, save
from app.core.decorators import login_required
from app.core.modules import F
from app.core.permissions import admin, require
from app.core.security import audit, field
from app.core.ui import page
from app.core.utils import stamp
from app.repositories.document_repository import missing_documents
from app.services.document_service import required_documents, save_onboarding_document
from app.services.employee_service import has_profile_photo, validate_fields

# Note: profile_details (L12757-L13852) and HR managed-profile routes
# (hr_employee_profiles L15781-L16098, hr_employee_profile L16105-L16317,
# hr_edit_employee_profile L16324-L16334) depend on the managed-profile patch
# layer and stay separate for app/routes/hr_profiles.py.


# --- MY PROFILE (app.py L8129-L8202) ---
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():

    require("profile")

    if request.method == "POST":

        require("profile", "edit")

        save("""
            UPDATE users SET phone=? WHERE id=?
        """, (field("phone", 30), g.user["id"]))

        audit("Updated profile")

        flash("Profile saved.")

        return redirect(url_for("profile"))

    return page("My Profile", """

    <h1>My Profile</h1>

    <div class="card">

    <h2>{{ g.user.name }}</h2>

    {{ badge(g.user.status) }}

    <br><br>

    <form method="post">

    {{ token() }}

    <div class="form-grid">

    {% for label,key in [
        ('Full Name','name'),
        ('Company Email','email'),
        ('Employee ID','employee_code'),
        ('Department','department'),
        ('Designation','designation'),
        ('Joining Date','joining_date'),
        ('Access Role','role')
    ] %}

    <div class="form-group">
    <label>{{ label }}</label>
    <input value="{{ g.user[key] or '' }}" readonly>
    </div>

    {% endfor %}

    <div class="form-group">
    <label>Phone Number</label>
    <input name="phone" value="{{ g.user.phone or '' }}"
    {{ 'readonly' if not allowed('profile','edit') else '' }}>
    </div>

    </div>

    {% if allowed('profile','edit') %}
    <button class="btn">Save Profile</button>
    {% else %}
    <p class="muted">Your profile access is read-only.</p>
    {% endif %}

    </form>

    </div>

    """)


# --- PERSONAL SETTINGS / PREFERENCES (app.py L8209-L8308) ---
@app.route("/preferences", methods=["GET", "POST"])
@login_required
def preferences():

    require("settings")

    fields = [

        F("theme", "Website Theme", "select", True, [
            "Light", "Dark", "Soft", "Contrast"
        ]),

        F("language", "Preferred Language", "select", True, [
            "English", "Arabic", "Hindi",
            "Urdu", "Malayalam", "Tamil", "Tagalog"
        ]),

        F("timezone", "Display Time Zone", "select", True, [
            "Asia/Dubai", "Asia/Kolkata", "Asia/Karachi",
            "Asia/Manila", "Europe/London", "UTC"
        ]),

        F("date_format", "Date Format", "select", True, [
            "%d %B %Y", "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d"
        ])

    ]

    if request.method == "POST":

        require("settings", "edit")

        data = validate_fields(fields)

        save("""
            INSERT INTO preferences
            (user_id,theme,language,timezone,date_format)
            VALUES (?,?,?,?,?)
            ON CONFLICT(user_id)
            DO UPDATE SET
                theme=excluded.theme,
                language=excluded.language,
                timezone=excluded.timezone,
                date_format=excluded.date_format
        """, (
            g.user["id"],
            data["theme"],
            data["language"],
            data["timezone"],
            data["date_format"]
        ))

        audit("Updated personal settings")

        flash("Settings saved.")

        return redirect(url_for("preferences"))

    return page("Personal Settings", """

    <h1>Personal Settings</h1>

    <div class="card">

    <h2>Theme, Language, Time & Date</h2>

    <form method="post">

    {{ token() }}

    <div class="form-grid">

    {% for f in fields %}

    {{ input_field(
        f,preference[f.name],
        not allowed('settings','edit')
    ) }}

    {% endfor %}

    </div>

    <div class="clock display-clock"></div>

    <p class="muted">
    Preferred language is saved as a profile preference.
    Full interface translation is not included.
    Attendance always uses official UAE time.
    </p>

    {% if allowed('settings','edit') %}
    <button class="btn">Save Settings</button>
    {% endif %}

    </form>

    </div>

    """, fields=fields)


# --- PROFILE PICTURE STORAGE HELPER (app.py L9278-L9362) ---
def save_profile_picture(uid):

    uploaded = request.files.get("photo")

    if not uploaded or not uploaded.filename:

        abort(400)

    raw = uploaded.read(
        5 * 1024 * 1024 + 1
    )

    if not raw:

        abort(400)

    if len(raw) > 5 * 1024 * 1024:

        abort(413)

    try:

        with Image.open(io.BytesIO(raw)) as image:

            if image.format not in ("JPEG", "PNG"):

                abort(400)

            if image.width * image.height > 20_000_000:

                abort(400)

            image.load()

            image = ImageOps.exif_transpose(
                image
            ).convert("RGB")

            image.thumbnail((600, 600))

            output = io.BytesIO()

            image.save(

                output,

                format="JPEG",

                quality=85

            )

    except (

        OSError,

        ValueError,

        Image.DecompressionBombError

    ):

        abort(400)

    save("""

        INSERT INTO profile_photos

        (user_id,jpeg)

        VALUES (?,?)

        ON CONFLICT(user_id)

        DO UPDATE SET jpeg=excluded.jpeg

    """, (

        uid,

        output.getvalue()

    ))

    audit("Updated profile photograph")


# --- PROFILE PICTURE ROUTE (app.py L9369-L9408) ---
@app.get("/profile-picture/<int:uid>")
@login_required
def profile_picture(uid):

    # HR can view employee profile pictures.
    # Employees can view only their own picture.

    if not admin() and g.user["id"] != uid:

        abort(404)

    photograph = row("""

        SELECT jpeg

        FROM profile_photos

        WHERE user_id=?

    """, (uid,))

    if not photograph:

        abort(404)

    return Response(

        photograph["jpeg"],

        mimetype="image/jpeg",

        headers={

            "Cache-Control": "private, no-store",

            "X-Content-Type-Options": "nosniff"

        }

    )


# --- FIRST ONBOARDING (app.py L9549-L9905) ---
@app.route(
    "/first-onboarding",
    methods=["GET", "POST"]
)
@login_required
def first_onboarding():

    if admin():

        return redirect(url_for("profile"))

    uid = g.user["id"]

    required = required_documents(g.user)

    if request.method == "POST":

        action = field("action")

        # UPLOAD PERSONAL PROFILE PHOTO

        if action == "photo":

            save_profile_picture(uid)

            flash("Profile photograph saved.")

        # UPLOAD REQUIRED DOCUMENT

        elif action == "document":

            category = field("category")

            expiry = field("expiry")

            if category not in required:

                abort(400)

            if save_onboarding_document(
                uid,
                category,
                expiry
            ):

                flash(
                    category + " submitted for HR verification."
                )

        # COMPLETE ONBOARDING

        elif action == "finish":

            missing = missing_documents(g.user)

            if not has_profile_photo(uid):

                flash(

                    "Upload your profile photograph first.",

                    "error"

                )

            elif missing:

                flash(

                    "Required documents are missing: "
                    + ", ".join(missing),

                    "error"

                )

            else:

                save("""

                    UPDATE users

                    SET onboarded_at=?

                    WHERE id=?

                """, (

                    stamp(),

                    uid

                ))

                audit("Completed employee onboarding")

                flash("Welcome to your employee workspace.")

                return redirect(url_for("profile"))

        else:

            abort(400)

        return redirect(
            url_for("first_onboarding")
        )

    missing = missing_documents(g.user)

    photo_exists = has_profile_photo(uid)

    total = len(required) + 1

    completed = (

        len(required)

        - len(missing)

        + int(photo_exists)

    )

    progress = round(
        completed / total * 100
    )

    return page("Employee Onboarding", """

    <div class="page-heading">

        <div>

            <h1>Welcome to STAR LINK</h1>

            <p class="muted">

                Complete your employee profile and
                mandatory documents before accessing
                your workspace.

            </p>

        </div>

    </div>

    <div class="card">

        <h2>Onboarding Progress</h2>

        <strong>{{ completed }} of {{ total }} completed</strong>

        <div class="workflow-progress-track">

            <div
                class="workflow-progress-fill"
                style="width:{{ progress }}%"
            ></div>

        </div>

        <p>{{ progress }}% completed</p>

    </div>

    <div class="workflow-document">

        <h2>1. Profile Photograph</h2>

        {% if photo_exists %}

            <img
                src="{{ url_for('profile_picture',uid=g.user.id) }}"
                style="width:100px;height:100px;object-fit:cover;border-radius:10px"
                alt="Your profile photograph"
            >

            <p class="green">Photograph submitted</p>

        {% endif %}

        <form method="post" enctype="multipart/form-data">

            {{ token() }}

            <input
                type="hidden"
                name="action"
                value="photo"
            >

            <label>Upload your profile photograph</label>

            <input
                type="file"
                name="photo"
                accept="image/jpeg,image/png"
                required
            >

            <p class="muted">

                JPG or PNG, maximum 5 MB.

            </p>

            <button class="btn btn-purple">

                Save Photograph

            </button>

        </form>

    </div>

    {% for category in required %}

        <div class="workflow-document">

            <div class="workflow-request-header">

                <h2>{{ loop.index + 1 }}. {{ category }}</h2>

                {% if category in missing %}

                    {{ badge('Pending') }}

                {% else %}

                    {{ badge('Submitted') }}

                {% endif %}

            </div>

            <form
                method="post"
                enctype="multipart/form-data"
            >

                {{ token() }}

                <input
                    type="hidden"
                    name="action"
                    value="document"
                >

                <input
                    type="hidden"
                    name="category"
                    value="{{ category }}"
                >

                <div class="form-grid">

                    <div>

                        <label>Upload Document *</label>

                        <input
                            type="file"
                            name="document"
                            accept=".pdf,.jpg,.jpeg,.png"
                            required
                        >

                        <p class="muted">

                            PDF, JPG or PNG. Maximum 8 MB.

                        </p>

                    </div>

                    <div>

                        <label>Expiry Date *</label>

                        <input
                            type="date"
                            name="expiry"
                            min="{{ today }}"
                            required
                        >

                    </div>

                </div>

                <br>

                <button class="btn">

                    Submit Document

                </button>

            </form>

        </div>

    {% endfor %}

    <div class="card">

        <div class="workflow-note">

            Your documents are submitted privately
            for HR verification.

        </div>

        <form method="post">

            {{ token() }}

            <input
                type="hidden"
                name="action"
                value="finish"
            >

            <button
                class="btn btn-purple btn-block"
                {% if missing or not photo_exists %}
                    disabled
                    style="opacity:.5"
                {% endif %}
            >

                Complete Onboarding and Open Profile

            </button>

        </form>

    </div>

    """,

        required=required,

        missing=missing,

        photo_exists=photo_exists,

        completed=completed,

        total=total,

        progress=progress

    )


# --- SAVE PERSONAL THEME (app.py L20074-L20113) ---
@app.post("/personal-theme")
@login_required
def sl_save_theme():

    theme = request.form.get("theme", "").strip()

    if theme not in ("Light", "Dark"):

        abort(400)

    # Only update the signed-in employee's theme.
    # All other preferences remain unchanged.

    save("""

        INSERT INTO preferences

        (user_id, theme)

        VALUES (?,?)

        ON CONFLICT(user_id)

        DO UPDATE SET

            theme=excluded.theme

    """, (

        g.user["id"],

        theme

    ))

    return {

        "theme": theme

    }
