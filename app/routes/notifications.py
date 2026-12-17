import hmac as nt3_hmac
import secrets

from flask import abort, g, jsonify as nc2_jsonify, jsonify as nt3_jsonify, redirect, request, session, url_for

from app import app
from app.core.database import db, row, rows
from app.core.decorators import login_required
from app.core.modules import MODULES
from app.core.permissions import admin, allowed
from app.core.ui import page
from app.core.utils import stamp
from app.services.notification_service import (
    SL_FIX_SHAREABLE,
    nc2_data,
    nc2_event_title,
    nc2_time,
    nt3_approval,
    nt3_document_title,
    nt3_event,
    sl_fix_pending_approvals,
)

# NOTE: View-function overrides belong in final app/__init__.py wiring:
# - app.view_functions["sl_fix_notifications"] = nc2_centre  (app.py L57597)
# - app.view_functions["nc2_live"] = nt3_bell_feed  (app.py L58632-L58644)
# - app.view_functions["gtn_live_notifications"] = nt3_bell_feed  (if registered)


# --- NOTIFICATION COUNT (app.py L23706-L23740) ---
@app.get("/portal-notifications/count")
@login_required
def sl_fix_notification_count():

    item = row("""

        SELECT COUNT(*) AS total

        FROM sl_notifications

        WHERE user_id=?

        AND read_at IS NULL

    """, (g.user["id"],))

    unread = item["total"]

    unread += sum(

        not item["read"]

        for item in sl_fix_pending_approvals()

    )

    return {

        "unread": unread

    }, 200, {

        "Cache-Control": "private, no-store"

    }


# --- NOTIFICATION DESTINATION HELPER (app.py L23747-L23784) ---
def sl_fix_destination(item):

    module = item["module"]

    if item["kind"] == "addressed":

        if "sl_my_inbox" in app.view_functions:

            return url_for("sl_my_inbox")

    if module == "registration" and admin():

        return url_for("workforce")

    if module == "announcements":

        if (
            "communication" in app.view_functions
            and allowed("announcements")
        ):

            return url_for("communication")

    if module in MODULES and allowed(module):

        return url_for(
            "module_page",
            module=module
        )

    if (
        module in SL_FIX_SHAREABLE
        and "sl_my_inbox" in app.view_functions
    ):

        return url_for("sl_my_inbox")

    return url_for("dashboard")


# --- PORTAL NOTIFICATIONS PAGE (app.py L23791-L24216) ---
@app.get("/portal-notifications")
@login_required
def sl_fix_notifications():

    uid = g.user["id"]

    page_number = max(

        1,

        request.args.get(
            "page",
            1,
            type=int
        )

    )

    events = []

    for item in rows("""

        SELECT *

        FROM sl_notifications

        WHERE user_id=?

        ORDER BY id DESC

        LIMIT 50 OFFSET ?

    """, (

        uid,

        (page_number - 1) * 50

    )):

        event = dict(item)

        event["title"] = MODULES.get(

            item["module"], {}

        ).get(

            "title",

            item["module"].replace("-", " ").title()

        )

        event["url"] = sl_fix_destination(item)

        events.append(event)

    approvals = sl_fix_pending_approvals()

    return page(

        "Notification Centre",

        """

        <div class="sl-fix-notification-heading">

            <div>

                <h1>Notifications</h1>

                <p class="muted">

                    Your requests, approvals and workplace updates.

                </p>

            </div>

            <form method="post"
                  action="{{ url_for('sl_fix_mark_read') }}">

                <input type="hidden"
                       name="csrf"
                       value="{{ csrf() }}">

                <input type="hidden"
                       name="mode"
                       value="all">

                <button class="btn btn-purple">

                    Mark All as Read

                </button>

            </form>

        </div>


        <div class="card">

            <h2>Approvals Requiring Your Attention</h2>

            <p class="muted">

                {{ approvals|length }} requests awaiting your decision

            </p>

            <div class="table-wrap">

                <table class="sl-fix-notification-table">

                    <thead>

                        <tr>

                            <th>Employee</th>

                            <th>Request</th>

                            <th>Notification</th>

                            <th>Actions</th>

                        </tr>

                    </thead>

                    <tbody>

                        {% for item in approvals %}

                        <tr class="{{
                            '' if item.read else 'sl-fix-unread'
                        }}">

                            <td>

                                {{ item.employee }}

                            </td>

                            <td>

                                <strong>{{ item.title }}</strong>

                                <small>#{{ item.record_id }}</small>

                            </td>

                            <td>

                                Your approval is required.

                                {% if not item.read %}

                                    <span class="sl-fix-new">

                                        New

                                    </span>

                                {% endif %}

                            </td>

                            <td>

                                <div class="inline">

                                    <a class="btn btn-small btn-purple"
                                       href="{{ item.url }}">

                                        Review Request

                                    </a>

                                    {% if not item.read %}

                                    <form method="post"
                                          action="{{ url_for(
                                              'sl_fix_mark_read'
                                          ) }}">

                                        <input type="hidden"
                                               name="csrf"
                                               value="{{ csrf() }}">

                                        <input type="hidden"
                                               name="mode"
                                               value="approval">

                                        <input type="hidden"
                                               name="key"
                                               value="{{ item.key }}">

                                        <button class="btn btn-light btn-small">

                                            Mark Read

                                        </button>

                                    </form>

                                    {% endif %}

                                </div>

                            </td>

                        </tr>

                        {% else %}

                        <tr>

                            <td colspan="4">

                                No pending approvals.

                            </td>

                        </tr>

                        {% endfor %}

                    </tbody>

                </table>

            </div>

        </div>


        <div class="card">

            <h2>Recent Notifications</h2>

            <div class="table-wrap">

                <table class="sl-fix-notification-table">

                    <thead>

                        <tr>

                            <th>Module</th>

                            <th>Notification</th>

                            <th>Date & Time (UAE)</th>

                            <th>Status</th>

                            <th>Actions</th>

                        </tr>

                    </thead>

                    <tbody>

                        {% for item in events %}

                        <tr class="{{
                            '' if item.read_at else 'sl-fix-unread'
                        }}">

                            <td>

                                <strong>{{ item.title }}</strong>

                                {% if item.record_id %}

                                    <small>#{{ item.record_id }}</small>

                                {% endif %}

                            </td>

                            <td>

                                {{ item.message }}

                            </td>

                            <td>

                                {{ sl_uae_notification_time(item) }}

                            </td>

                            <td>

                                {% if item.read_at %}

                                    Read

                                {% else %}

                                    <span class="sl-fix-new">

                                        New

                                    </span>

                                {% endif %}

                            </td>

                            <td>

                                <div class="inline">

                                    <a class="btn btn-small btn-purple"
                                       href="{{ item.url }}">

                                        Open

                                    </a>

                                    {% if not item.read_at %}

                                    <form method="post"
                                          action="{{ url_for(
                                              'sl_fix_mark_read'
                                          ) }}">

                                        <input type="hidden"
                                               name="csrf"
                                               value="{{ csrf() }}">

                                        <input type="hidden"
                                               name="mode"
                                               value="single">

                                        <input type="hidden"
                                               name="id"
                                               value="{{ item.id }}">

                                        <button class="btn btn-small btn-light">

                                            Mark Read

                                        </button>

                                    </form>

                                    {% endif %}

                                </div>

                            </td>

                        </tr>

                        {% else %}

                        <tr>

                            <td colspan="5">

                                No notifications yet.

                            </td>

                        </tr>

                        {% endfor %}

                    </tbody>

                </table>

            </div>

            <div class="sl-fix-pagination">

                {% if page_number > 1 %}

                    <a class="btn btn-light"
                       href="{{ url_for(
                           'sl_fix_notifications',
                           page=page_number-1
                       ) }}">

                        Previous

                    </a>

                {% endif %}

                <span>Page {{ page_number }}</span>

                {% if events|length == 50 %}

                    <a class="btn btn-light"
                       href="{{ url_for(
                           'sl_fix_notifications',
                           page=page_number+1
                       ) }}">

                        Next

                    </a>

                {% endif %}

            </div>

        </div>

        """,

        events=events,

        approvals=approvals,

        page_number=page_number

    )


# --- MARK NOTIFICATIONS READ (app.py L24223-L24342) ---
@app.post("/portal-notifications/read")
@login_required
def sl_fix_mark_read():

    import secrets

    submitted = request.form.get("csrf", "")

    expected = session.get("csrf", "")

    if not expected or not secrets.compare_digest(
        submitted,
        expected
    ):

        abort(403)

    uid = g.user["id"]

    mode = request.form.get("mode", "")

    if mode not in (
        "all", "single", "approval"
    ):

        abort(400)

    connection = db()

    try:

        connection.execute("BEGIN IMMEDIATE")

        if mode == "all":

            connection.execute("""

                UPDATE sl_notifications

                SET read_at=?

                WHERE user_id=?
                AND read_at IS NULL

            """, (

                stamp(),

                uid

            ))

        elif mode == "single":

            notification_id = request.form.get(
                "id",
                type=int
            )

            connection.execute("""

                UPDATE sl_notifications

                SET read_at=?

                WHERE id=?
                AND user_id=?

            """, (

                stamp(),

                notification_id,

                uid

            ))

        if mode in ("all", "approval"):

            key = request.form.get("key", "")

            for item in sl_fix_pending_approvals():

                if mode == "all" or item["key"] == key:

                    connection.execute("""

                        INSERT OR IGNORE INTO
                        sl_approval_notification_reads

                        (
                            user_id,
                            notification_key,
                            read_at
                        )

                        VALUES (?,?,?)

                    """, (

                        uid,

                        item["key"],

                        stamp()

                    ))

        connection.commit()

    except Exception:

        connection.rollback()

        raise

    return redirect(
        url_for("sl_fix_notifications")
    )


# --- NOTIFICATION CENTRE V2 LIVE FEED (app.py L57179-L57228) ---
@app.get("/portal-notifications/v2/live")
@login_required
def nc2_live():

    unread, approvals = nc2_data()

    items = []

    for item in approvals:

        if item["read"]:
            continue

        items.append({
            "title": item["title"] + " Approval",
            "message": (
                item["employee"]
                + " requires your approval."
            ),
            "time": "Awaiting your decision",
            "read": False
        })

    events = rows("""
        SELECT *
        FROM sl_notifications
        WHERE user_id=?
        ORDER BY
            CASE WHEN read_at IS NULL THEN 0 ELSE 1 END,
            id DESC
        LIMIT 8
    """, (g.user["id"],))

    for item in events:

        items.append({
            "title": nc2_event_title(item),
            "message": item["message"],
            "time": nc2_time(item),
            "read": bool(item["read_at"])
        })

    response = nc2_jsonify({
        "unread": unread,
        "items": items[:8]
    })

    response.headers["Cache-Control"] = "private, no-store"

    return response


# --- NOTIFICATION CENTRE V2 TEMPLATE (app.py L57235-L57513) ---
NC2_TEMPLATE = """

<div class="nc2-page">

    <div class="nc2-heading">

        <div>

            <h1>Notifications</h1>

            <p class="muted">

                Stay updated with your requests,
                approvals and workplace activities.

            </p>

        </div>

        <form method="post"
              action="{{ url_for('sl_fix_mark_read') }}">

            {{ token() }}

            <input type="hidden"
                   name="mode"
                   value="all">

            <button class="nc2-button">

                Mark All as Read

            </button>

        </form>

    </div>

    <div class="nc2-summary">

        <div class="nc2-stat">

            <span>Unread Notifications</span>

            <strong>{{ nc2_unread }}</strong>

        </div>

        <div class="nc2-stat">

            <span>Pending Approvals</span>

            <strong>{{ nc2_pending }}</strong>

        </div>

    </div>

    <div class="card">

        <div class="nc2-tabs">

            <a
                class="{{ 'active'
                    if not nc2_only_unread else '' }}"

                href="{{ url_for('sl_fix_notifications') }}">

                All Notifications

            </a>

            <a
                class="{{ 'active'
                    if nc2_only_unread else '' }}"

                href="{{ url_for(
                    'sl_fix_notifications',
                    unread=1
                ) }}">

                Unread Only

            </a>

        </div>

        {% for item in nc2_approvals %}

        <article class="nc2-item
            {{ 'unread' if not item.read else '' }}">

            <div class="nc2-icon">✓</div>

            <div class="nc2-content">

                <strong>{{ item.title }} Approval</strong>

                <p>

                    {{ item.employee }} has submitted
                    a request requiring your approval.

                </p>

                <small>

                    Request #{{ item.record_id }}
                    · Awaiting Approval

                </small>

            </div>

            <div class="nc2-actions">

                <a class="nc2-button"
                   href="{{ item.url }}">

                    Review Request

                </a>

                {% if not item.read %}

                <form method="post"

                      action="{{ url_for(
                          'sl_fix_mark_read'
                      ) }}">

                    {{ token() }}

                    <input type="hidden"
                           name="mode"
                           value="approval">

                    <input type="hidden"
                           name="key"
                           value="{{ item.key }}">

                    <button class="nc2-button secondary">

                        Mark Read

                    </button>

                </form>

                {% endif %}

            </div>

        </article>

        {% endfor %}


        {% for item in nc2_events %}

        <article class="nc2-item
            {{ 'unread' if not item.read_at else '' }}">

            <div class="nc2-icon">●</div>

            <div class="nc2-content">

                <strong>{{ item.title }}</strong>

                <p>{{ item.message }}</p>

                <small>{{ item.display_time }} UAE</small>

            </div>

            <div class="nc2-actions">

                <a class="nc2-button secondary"
                   href="{{ item.url }}">

                    Open

                </a>

                {% if not item.read_at %}

                <form method="post"

                      action="{{ url_for(
                          'sl_fix_mark_read'
                      ) }}">

                    {{ token() }}

                    <input type="hidden"
                           name="mode"
                           value="single">

                    <input type="hidden"
                           name="id"
                           value="{{ item.id }}">

                    <button class="nc2-button secondary">

                        Mark Read

                    </button>

                </form>

                {% endif %}

            </div>

        </article>

        {% endfor %}


        {% if not nc2_events and not nc2_approvals %}

        <div class="nc2-empty">

            <h3>You're all caught up!</h3>

            <p>No notifications to display.</p>

        </div>

        {% endif %}


        <div class="nc2-pagination">

            {% if nc2_page > 1 %}

            <a class="nc2-button secondary"

               href="{{ url_for(
                   'sl_fix_notifications',
                   page=nc2_page-1,
                   unread=1 if nc2_only_unread else 0
               ) }}">

                Previous

            </a>

            {% endif %}

            {% if nc2_more %}

            <a class="nc2-button secondary"

               href="{{ url_for(
                   'sl_fix_notifications',
                   page=nc2_page+1,
                   unread=1 if nc2_only_unread else 0
               ) }}">

                Next

            </a>

            {% endif %}

        </div>

    </div>

    <p class="nc2-version">

        STAR LINK · Notification Centre V2

    </p>

</div>

"""


# --- NOTIFICATION CENTRE V2 PAGE (app.py L57520-L57594) ---
@login_required
def nc2_centre():

    uid = g.user["id"]

    only_unread = request.args.get("unread") == "1"

    page_number = max(
        1,
        request.args.get("page", 1, type=int)
    )

    unread, approvals = nc2_data()

    sql = """
        SELECT *
        FROM sl_notifications
        WHERE user_id=?
    """

    if only_unread:

        sql += " AND read_at IS NULL"

    sql += """
        ORDER BY id DESC
        LIMIT 51 OFFSET ?
    """

    records = rows(
        sql,
        (uid, (page_number - 1) * 50)
    )

    events = []

    for original in records[:50]:

        item = dict(original)

        item["title"] = nc2_event_title(original)

        item["display_time"] = nc2_time(original)

        item["url"] = sl_fix_destination(original)

        events.append(item)

    visible_approvals = [
        item for item in approvals
        if not only_unread or not item["read"]
    ]

    response = app.make_response(
        page(
            "Notifications",
            NC2_TEMPLATE,
            nc2_events=events,
            nc2_approvals=(
                visible_approvals
                if page_number == 1 else []
            ),
            nc2_unread=unread,
            nc2_pending=len(approvals),
            nc2_only_unread=only_unread,
            nc2_page=page_number,
            nc2_more=len(records) > 50
        )
    )

    response.headers["Cache-Control"] = "private, no-store"

    response.headers["X-Star-Link-Notifications"] = "V2"

    return response


# --- CLICKABLE NOTIFICATIONS V3 BELL FEED (app.py L58558-L58629) ---
@login_required
def nt3_bell_feed():

    uid = g.user["id"]

    approvals = sl_fix_pending_approvals()

    unread = row("""

        SELECT COUNT(*) AS total

        FROM sl_notifications

        WHERE user_id=?

        AND read_at IS NULL

    """, (uid,))["total"]

    unread += sum(
        not item["read"]
        for item in approvals
    )

    events = rows("""

        SELECT *

        FROM sl_notifications

        WHERE user_id=?

        ORDER BY

            CASE WHEN read_at IS NULL
                 THEN 0 ELSE 1 END,

            id DESC

        LIMIT 8

    """, (uid,))

    items = [

        nt3_approval(item)

        for item in approvals

        if not item["read"]

    ]

    items.extend(
        nt3_event(item) for item in events
    )

    response = nt3_jsonify({

        "unread": unread,

        "approval_count": len(approvals),

        "items": items[:8]

    })

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    return response


# --- LIVE POP-UP NOTIFICATION FEED (app.py L58651-L58733) ---
@app.get("/portal-notifications/toast-feed")
@login_required
def nt3_live():

    uid = g.user["id"]

    after = request.args.get(
        "after",
        type=int
    )

    latest = row("""

        SELECT COALESCE(MAX(id),0) AS latest

        FROM sl_notifications

        WHERE user_id=?

    """, (uid,))["latest"]

    events = []

    cursor = latest

    # First visit establishes a baseline so that old
    # notifications do not flood the screen.

    if after is not None and 0 <= after <= latest:

        records = rows("""

            SELECT *

            FROM sl_notifications

            WHERE user_id=?

            AND id>?

            ORDER BY id ASC

            LIMIT 100

        """, (uid, after))

        cursor = after

        for item in records:

            cursor = item["id"]

            if not item["read_at"]:

                events.append(
                    nt3_event(item)
                )

    approvals = [

        nt3_approval(item)

        for item in sl_fix_pending_approvals()

        if not item["read"]

    ]

    response = nt3_jsonify({

        "cursor": cursor,

        "events": events,

        "approvals": approvals

    })

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    return response


# --- OPEN NOTIFICATION TARGET (app.py L58740-L58926) ---
@app.post("/portal-notifications/toast-open")
@login_required
def nt3_open():

    expected = session.get("csrf", "")

    supplied = request.form.get("csrf", "")

    if not expected or not nt3_hmac.compare_digest(

        expected,

        supplied

    ):

        abort(403)

    uid = g.user["id"]

    kind = request.form.get(
        "notification_type", ""
    )

    notification_id = request.form.get(
        "notification_id", ""
    )

    destination = url_for(
        "sl_fix_notifications"
    )

    connection = db()

    try:

        # APPROVAL NOTIFICATION

        if kind == "approval":

            selected = next(

                (

                    item

                    for item
                    in sl_fix_pending_approvals()

                    if item["key"] == notification_id

                ),

                None

            )

            if selected:

                destination = selected["url"]

                connection.execute("""

                    INSERT OR IGNORE INTO
                    sl_approval_notification_reads

                    (
                        user_id,
                        notification_key,
                        read_at
                    )

                    VALUES (?,?,?)

                """, (

                    uid,

                    notification_id,

                    stamp()

                ))


        # NORMAL NOTIFICATION / TAGGED REQUEST

        elif kind == "event":

            event = row("""

                SELECT *

                FROM sl_notifications

                WHERE id=?

                AND user_id=?

            """, (

                notification_id,

                uid

            ))

            if not event:
                abort(404)

            target = sl_fix_destination(event)

            if target != url_for("dashboard"):

                destination = target

            # If this is an addressed request that is
            # currently awaiting this user's approval,
            # open its review page instead.

            if event["kind"] in (
                "addressed", "approval"
            ):

                prefix = (

                    f"{event['module']}:"

                    f"{event['record_id']}:"

                )

                for approval in sl_fix_pending_approvals():

                    if approval["key"].startswith(prefix):

                        destination = approval["url"]

                        break

            connection.execute("""

                UPDATE sl_notifications

                SET read_at=COALESCE(read_at,?)

                WHERE id=?

                AND user_id=?

            """, (

                stamp(),

                notification_id,

                uid

            ))

        else:

            abort(400)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

    # Do not allow arbitrary external redirect URLs.

    if (

        not destination.startswith("/")

        or destination.startswith("//")

    ):

        destination = url_for(
            "sl_fix_notifications"
        )

    return redirect(destination)
