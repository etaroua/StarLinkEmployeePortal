from flask import abort, flash, redirect, request, url_for

from app import app
from app.core.database import insert, row, rows, save
from app.core.decorators import admin_required, login_required
from app.core.permissions import admin, require
from app.core.security import audit, field
from app.core.ui import page
from app.core.utils import stamp


# --- COMPANY COMMUNICATION (app.py L7938-L8043) ---
@app.route("/Communication", methods=["GET", "POST"])
@login_required
def communication():

    require("announcements")

    if request.method == "POST":

        if not admin():
            abort(403)

        title = field("title", 150)
        message = field("message")

        if not title or not message:
            abort(400)

        insert("announcements", {
            "title": title,
            "message": message,
            "created_at": stamp()
        })

        audit("Published announcement")

        flash("Announcement published.")

        return redirect(url_for("communication"))

    return page("Communication", """

    <h1>Company Communication</h1>

    <p class="muted">Official company announcements and HR updates.</p>

    {% if admin() %}

    <div class="card">

    <h2>Publish Announcement</h2>

    <form method="post">

    {{ token() }}

    <div class="form-group">
    <label>Title</label>
    <input name="title" required>
    </div>

    <div class="form-group">
    <label>Message</label>
    <textarea name="message" required></textarea>
    </div>

    <button class="btn btn-purple">Publish</button>

    </form>
    </div>

    {% endif %}

    {% for item in records %}

    <div class="card">

    <h2>{{ item.title }}</h2>

    <p class="prewrap">{{ item.message }}</p>

    <p class="muted">Human Resources · {{ item.created_at }}</p>

    {% if admin() %}

    <div class="inline">

    <a class="btn btn-small btn-light"
    href="{{ url_for('edit_announcement',record_id=item.id) }}">
    Edit
    </a>

    <form method="post"
    action="{{ url_for('delete_announcement',record_id=item.id) }}"
    onsubmit="return confirm('Delete announcement?')">

    {{ token() }}

    <button class="btn btn-small btn-red">Delete</button>

    </form>

    </div>

    {% endif %}

    </div>

    {% else %}

    <div class="card empty">No announcements available.</div>

    {% endfor %}

    """, records=rows("""
        SELECT * FROM announcements ORDER BY id DESC
    """))


# --- EDIT ANNOUNCEMENT (app.py L8046-L8106) ---
@app.route(
    "/announcement/<int:record_id>/edit",
    methods=["GET", "POST"]
)
@admin_required
def edit_announcement(record_id):

    item = row(
        "SELECT * FROM announcements WHERE id=?",
        (record_id,)
    )

    if not item:
        abort(404)

    if request.method == "POST":

        title = field("title", 150)
        message = field("message")

        if not title or not message:
            abort(400)

        save("""
            UPDATE announcements
            SET title=?,message=? WHERE id=?
        """, (title, message, record_id))

        audit(f"Edited announcement #{record_id}")

        flash("Announcement updated.")

        return redirect(url_for("communication"))

    return page("Edit Announcement", """

    <h1>Edit Announcement</h1>

    <div class="card">

    <form method="post">

    {{ token() }}

    <div class="form-group">
    <label>Title</label>
    <input name="title" value="{{ item.title }}" required>
    </div>

    <div class="form-group">
    <label>Message</label>
    <textarea name="message" required>{{ item.message }}</textarea>
    </div>

    <button class="btn">Save Changes</button>

    </form>

    </div>

    """, item=item)


# --- DELETE ANNOUNCEMENT (app.py L8109-L8122) ---
@app.post("/announcement/<int:record_id>/delete")
@admin_required
def delete_announcement(record_id):

    save(
        "DELETE FROM announcements WHERE id=?",
        (record_id,)
    )

    audit(f"Deleted announcement #{record_id}")

    flash("Announcement deleted.")

    return redirect(url_for("communication"))


# --- ANNOUNCEMENTS ALIAS (app.py L8649-L8655) ---
@app.route("/announcements")
@login_required
def announcement_alias():

    require("announcements")

    return redirect(url_for("communication"))
