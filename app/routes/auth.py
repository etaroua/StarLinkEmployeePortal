import sqlite3

from flask import flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app import app
from app.core.database import db, insert, row, save
from app.core.decorators import login_required
from app.core.security import audit, field, signature
from app.core.ui import page
from app.core.utils import stamp
from app.models.user import employee_error
from app.services.employee_service import employee_fields, validate_fields


# --- HOME / LOGIN / LOGOUT (app.py L3794-L3898) ---
@app.route("/")
def home():
    return redirect(
        url_for("dashboard" if g.user else "login")
    )


@app.route("/login", methods=["GET", "POST"])
def login():

    if g.user:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        email = field("email", 200).lower()
        password = request.form.get("password", "")

        user = row(
            "SELECT * FROM users WHERE lower(email)=?",
            (email,)
        )

        if not user or not check_password_hash(
            user["password"], password
        ):

            flash("Incorrect email or password.", "error")

        elif user["status"] != "Approved":

            flash(
                "Your account requires HR approval "
                "or has been disabled.",
                "error"
            )

        else:

            session.clear()
            session["user_id"] = user["id"]
            session["auth_signature"] = signature(user["password"])
            session.permanent = True

            g.user = user

            audit("Signed into STAR LINK")

            if user["must_change_password"]:
                return redirect(url_for("password_settings"))

            return redirect(url_for("dashboard"))

    return page("Login", """

    <h1>Welcome back</h1>

    <p class="muted">
    Sign in to your STAR LINK employee workspace.
    </p>

    <br>

    <form method="post">

    {{ token() }}

    <div class="form-group">
    <label>Company Email</label>
    <input type="email" name="email"
    placeholder="Enter your email"
    autocomplete="username" required>
    </div>

    <div class="form-group">
    <label>Password</label>
    <input type="password" name="password"
    placeholder="Enter your password"
    autocomplete="current-password" required>
    </div>

    <button class="btn btn-purple btn-block">Sign In</button>

    </form>

    <p style="text-align:center;margin-top:25px">
    New employee?
    <a href="{{ url_for('signup') }}">Create an account</a>
    </p>

    <p class="muted" style="text-align:center">
    Account access is controlled by Human Resources.
    </p>

    """)


@app.post("/logout")
@login_required
def logout():

    audit("Signed out")
    session.clear()

    return redirect(url_for("login"))


# --- SIGNUP (app.py L4005-L4092) ---
@app.route("/signup", methods=["GET", "POST"])
def signup():

    if g.user:
        return redirect(url_for("dashboard"))

    fields = employee_fields()

    if request.method == "POST":

        data = validate_fields(fields)

        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        data["email"] = data["email"].lower()

        error = employee_error(data, password, confirm)

        if error:
            flash(error, "error")

        else:

            try:

                insert("users", {
                    **data,
                    "password": generate_password_hash(password),
                    "role": "Employee",
                    "status": "Pending",
                    "created_at": stamp()
                })

                flash(
                    "Registration successful. "
                    "HR must approve your account and grant access."
                )

                return redirect(url_for("login"))

            except sqlite3.IntegrityError:

                db().rollback()
                flash("Employee already exists.", "error")

    return page("Registration", """

    <h1>Employee Registration</h1>

    <p class="muted">
    Create your STAR LINK employee account.
    </p>

    <form method="post">

    {{ token() }}

    <div class="form-grid">

    {% for f in fields %}
    {{ input_field(f,request.form.get(f.name,'')) }}
    {% endfor %}

    <div class="form-group">
    <label>Password</label>
    <input type="password" name="password" minlength="10" required>
    </div>

    <div class="form-group">
    <label>Confirm Password</label>
    <input type="password" name="confirm" required>
    </div>

    </div>

    <button class="btn btn-purple btn-block">
    Register Employee
    </button>

    </form>

    <p style="text-align:center">
    Already registered?
    <a href="{{ url_for('login') }}">Sign In</a>
    </p>

    """, fields=fields)


# --- PASSWORD SETTINGS (app.py L8315-L8405) ---
@app.route("/settings/password", methods=["GET", "POST"])
@login_required
def password_settings():

    if request.method == "POST":

        old = request.form.get("old_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm", "")

        if not check_password_hash(g.user["password"], old):

            flash("Incorrect current password.", "error")

        elif not 10 <= len(new) <= 256:

            flash(
                "Use a password containing at least 10 characters.",
                "error"
            )

        elif new != confirm:

            flash("Passwords do not match.", "error")

        elif new == old:

            flash("Choose a different password.", "error")

        else:

            save("""
                UPDATE users
                SET password=?,must_change_password=0
                WHERE id=?
            """, (
                generate_password_hash(new),
                g.user["id"]
            ))

            audit("Changed account password")

            session.clear()

            flash("Password updated. Sign in again.")

            return redirect(url_for("login"))

    return page("Change Password", """

    <h1>Account Security</h1>

    <div class="card" style="max-width:650px">

    {% if g.user.must_change_password %}

    <div class="flash">
    You must change your temporary password
    before accessing the employee portal.
    </div>

    {% endif %}

    <h2>Change Password</h2>

    <form method="post">

    {{ token() }}

    <div class="form-group">
    <label>Current Password</label>
    <input type="password" name="old_password" required>
    </div>

    <div class="form-group">
    <label>New Password</label>
    <input type="password" name="new_password" minlength="10" required>
    </div>

    <div class="form-group">
    <label>Confirm New Password</label>
    <input type="password" name="confirm" required>
    </div>

    <button class="btn">Update Password</button>

    </form>

    </div>

    """)


# --- SETTINGS ALIAS (app.py L8658-L8662) ---
@app.route("/settings")
@login_required
def settings_alias():

    return redirect(url_for("password_settings"))
