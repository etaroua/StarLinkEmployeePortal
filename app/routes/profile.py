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
    <style>
      .onboarding{max-width:980px;margin:0 auto;padding-bottom:30px}.onboarding-hero{padding:28px 30px;margin:8px 0 20px;border-radius:16px;background:linear-gradient(125deg,#171717,#343434);color:#fff}.onboarding-hero h1{font-size:28px;color:#fff;margin:0 0 8px}.onboarding-hero p{margin:0;color:#dedede;max-width:680px}.onboarding-kicker{font-size:11px;text-transform:uppercase;letter-spacing:.12em;color:#c9c9c9;margin-bottom:9px;font-weight:700}.onboarding-progress{padding:20px 22px;margin-bottom:18px;border:1px solid #e5e5e5;border-radius:13px;background:#fff}.onboarding-progress-top{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}.onboarding-progress-top h2{font-size:15px;margin:0}.onboarding-percent{font-size:13px;font-weight:700}.onboarding-track{height:9px;background:#eee;border-radius:99px;overflow:hidden}.onboarding-fill{height:100%;background:#202020;border-radius:99px;transition:width .2s}.onboarding-steps{display:grid;gap:14px}.onboarding-step{padding:22px;border:1px solid #e5e5e5;border-radius:13px;background:#fff;box-shadow:0 2px 8px rgba(0,0,0,.03)}.onboarding-step-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px}.onboarding-step-head h2{font-size:16px;margin:0}.onboarding-step p{margin:8px 0;color:#707070}.onboarding-photo{display:flex;align-items:center;gap:16px;margin-bottom:14px}.onboarding-photo img{width:76px;height:76px;object-fit:cover;border-radius:12px;border:1px solid #e5e5e5}.onboarding-upload{display:block;width:100%;padding:12px;border:1px dashed #c9c9c9;border-radius:8px;background:#fafafa}.onboarding-form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.onboarding-form-grid label,.onboarding-step form>label{display:block;font-size:13px;font-weight:650;margin:0 0 7px}.onboarding-form-grid input,.onboarding-step input[type=file]{width:100%;min-height:42px}.onboarding-step input[type=file]{padding:8px;background:#fafafa;border:1px solid #ddd;border-radius:7px}.onboarding-submit{margin-top:14px}.onboarding-footer{padding:20px 22px;margin-top:16px;border:1px solid #e5e5e5;border-radius:13px;background:#fff}.onboarding-note{padding:13px 15px;margin-bottom:16px;border-radius:8px;background:#f5f5f5;color:#555;font-size:13px}.onboarding-finish{width:auto;min-width:280px}.onboarding-finish:disabled{cursor:not-allowed}@media(max-width:680px){.onboarding{padding:0 2px 24px}.onboarding-hero{padding:22px}.onboarding-form-grid{grid-template-columns:1fr}.onboarding-step{padding:17px}.onboarding-progress{padding:17px}.onboarding-finish{width:100%;min-width:0}}
    </style>
    <main class="onboarding">
      <header class="onboarding-hero">
        <div class="onboarding-kicker">Employee onboarding</div>
        <h1>Welcome to STAR LINK</h1>
        <p>Complete your employee profile and required documents to unlock your workspace. Your submissions are sent privately to HR for verification.</p>
      </header>

      <section class="onboarding-progress" aria-label="Onboarding progress">
        <div class="onboarding-progress-top"><h2>Your onboarding progress</h2><span class="onboarding-percent">{{ completed }} of {{ total }} steps · {{ progress }}%</span></div>
        <div class="onboarding-track"><div class="onboarding-fill" style="width:{{ progress }}%"></div></div>
      </section>

      <div class="onboarding-steps">
        <section class="onboarding-step">
          <div class="onboarding-step-head"><h2>1. Profile photograph</h2>{% if photo_exists %}{{ badge('Submitted') }}{% else %}{{ badge('Pending') }}{% endif %}</div>
          {% if photo_exists %}<div class="onboarding-photo"><img src="{{ url_for('profile_picture',uid=g.user.id) }}" alt="Your submitted profile photograph"><span class="muted">Photograph submitted</span></div>{% endif %}
          <form method="post" enctype="multipart/form-data">
            {{ token() }}<input type="hidden" name="action" value="photo">
            <label for="onboarding-photo">{% if photo_exists %}Replace your profile photograph{% else %}Upload your profile photograph{% endif %}</label>
            <input id="onboarding-photo" class="onboarding-upload" type="file" name="photo" accept="image/jpeg,image/png" required>
            <p>JPG or PNG · Maximum 5 MB</p>
            <button class="btn btn-purple onboarding-submit">Save photograph</button>
          </form>
        </section>

        {% for category in required %}
        <section class="onboarding-step">
          <div class="onboarding-step-head"><h2>{{ loop.index + 1 }}. {{ category }}</h2>{% if category in missing %}{{ badge('Pending') }}{% else %}{{ badge('Submitted') }}{% endif %}</div>
          <form method="post" enctype="multipart/form-data">
            {{ token() }}<input type="hidden" name="action" value="document"><input type="hidden" name="category" value="{{ category }}">
            <div class="onboarding-form-grid">
              <div><label for="file-{{ loop.index }}">Upload document <span class="red">*</span></label><input id="file-{{ loop.index }}" type="file" name="document" accept=".pdf,.jpg,.jpeg,.png" required><p>PDF, JPG or PNG · Maximum 8 MB</p></div>
              <div><label for="expiry-{{ loop.index }}">Expiry date <span class="red">*</span></label><input id="expiry-{{ loop.index }}" type="date" name="expiry" min="{{ today }}" required></div>
            </div>
            <button class="btn onboarding-submit">Submit {{ category }}</button>
          </form>
        </section>
        {% endfor %}
      </div>

      <section class="onboarding-footer">
        <div class="onboarding-note">Your documents are submitted privately for HR verification.</div>
        <form method="post">{{ token() }}<input type="hidden" name="action" value="finish"><button class="btn btn-purple onboarding-finish" {% if missing or not photo_exists %}disabled style="opacity:.55"{% endif %}>Complete onboarding and open profile</button></form>
      </section>
    </main>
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
