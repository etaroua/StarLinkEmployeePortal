import hmac as sl_wc_hmac

from flask import abort, flash, g, redirect, request, session, url_for

from app import app
from app.core.database import db
from app.core.decorators import login_required
from app.core.utils import stamp
from app.models.employee_record import owned_record
from app.services.work_completion import (
    sl_wc_can_change,
    sl_wc_enabled,
    sl_wc_notify,
    sl_wc_stamp,
)


# --- CLOSE, COMPLETE AND REOPEN REQUESTS (app.py L29666-L29936) ---
@app.post(
    "/work-completion-v2/<module>/<int:record_id>"
)
@login_required
def sl_wc_change(module, record_id):

    if not sl_wc_enabled(module):

        abort(404)

    expected = session.get("csrf", "")

    supplied = request.form.get("csrf", "")

    if not expected or not sl_wc_hmac.compare_digest(

        expected,

        supplied

    ):

        abort(403)

    action = request.form.get("action")

    if action not in ("close", "reopen"):

        abort(400)

    c = db()

    try:

        c.execute("BEGIN IMMEDIATE")

        item = owned_record(

            module,

            record_id,

            "view"

        )

        if not sl_wc_can_change(module, item):

            abort(403)

        existing = c.execute("""

            SELECT 1

            FROM sl_work_completion

            WHERE module=?

            AND record_id=?

        """, (

            module,

            record_id

        )).fetchone()

        # Prevent duplicate completion actions.
        if (

            (action == "close" and existing)

            or

            (action == "reopen" and not existing)

        ):

            c.rollback()

            return redirect(

                url_for(

                    "module_page",

                    module=module

                )

            )

        timestamp = sl_wc_stamp()

        # =============================================
        # CLOSE OR COMPLETE WORK
        # =============================================
        if action == "close":

            c.execute("""

                INSERT INTO sl_work_completion (

                    module,

                    record_id,

                    closed_at,

                    closed_by

                )

                VALUES (?,?,?,?)

            """, (

                module,

                record_id,

                timestamp,

                g.user["id"]

            ))

        # =============================================
        # REOPEN WORK
        # =============================================
        else:

            c.execute("""

                DELETE FROM sl_work_completion

                WHERE module=?

                AND record_id=?

            """, (

                module,

                record_id

            ))

        # =============================================
        # SAVE COMPLETE WORK HISTORY
        # =============================================
        c.execute("""

            INSERT INTO sl_work_history (

                module,

                record_id,

                action,

                actor_id,

                created_at

            )

            VALUES (?,?,?,?,?)

        """, (

            module,

            record_id,

            action,

            g.user["id"],

            timestamp

        ))

        # =============================================
        # SAVE AUDIT TRAIL
        # =============================================
        c.execute("""

            INSERT INTO audit_logs (

                user_id,

                action,

                created_at

            )

            VALUES (?,?,?)

        """, (

            g.user["id"],

            f"{action} {module} #{record_id}",

            stamp()

        ))

        # =============================================
        # SEND NOTIFICATIONS
        # =============================================
        sl_wc_notify(

            c,

            module,

            record_id,

            item["user_id"],

            action,

            timestamp

        )

        c.commit()

    except Exception:

        c.rollback()

        raise

    flash(

        "Work completed successfully."

        if action == "close"

        else "Work reopened successfully."

    )

    return redirect(

        url_for(

            "module_page",

            module=module

        )

    )
