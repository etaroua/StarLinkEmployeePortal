import io
import base64
import hmac as sx_hmac
import secrets
import sqlite3
import sqlite3 as sx_sqlite
import binascii
from datetime import (
    date as fh_date,
    date as slh_date,
    date as sx_date,
    datetime as sx_datetime,
    time as sx_time,
    timedelta as fh_timedelta,
    timedelta as slh_timedelta,
    timedelta as sx_delta,
    timezone as sx_timezone,
)

from flask import abort, flash, g, redirect, request, Response, session, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from PIL import Image, ImageOps, UnidentifiedImageError

from app import app
from app.core.database import db, row
from app.core.decorators import login_required
from app.core.permissions import admin, require
from app.core.security import field
from app.core.utils import now, stamp, today
from app.repositories.attendance_repository import current_attendance
from app.services.attendance_service import (
    slh_attendance_hours,
    slh_can_view_employee,
    sx_work_mode,
)

# --- WORKFORCE OPERATIONS HELPERS (app.py L44113, L44126-L44131, L44140-L44162) ---
SX_TZ = sx_timezone(sx_delta(hours=4))


def sx_now():
    return sx_datetime.now(SX_TZ)


def sx_stamp():
    return sx_now().strftime("%Y-%m-%d %H:%M:%S")


def sx_csrf():

    expected = session.get("csrf", "")
    supplied = request.form.get("csrf", "")

    if not expected or not sx_hmac.compare_digest(
        expected, supplied
    ):
        abort(403)


def sx_audit(connection, message):

    connection.execute("""
        INSERT INTO audit_logs (
            user_id, action, created_at
        )
        VALUES (?,?,?)
    """, (
        g.user["id"],
        message,
        sx_stamp()
    ))


# --- DAILY ATTENDANCE (app.py L6501-L6969) ---
def camera_signer():

    return URLSafeTimedSerializer(
        app.secret_key,
        salt="attendance-camera-v1"
    )


# =========================================================
# GENERATE SHORT-LIVED CAMERA SESSION
# =========================================================

@app.post("/attendance/camera-challenge")
@login_required
def attendance_camera_challenge():

    require("attendance", "create")

    action = field("action")

    current = current_attendance()

    if action not in {"in", "out"}:
        abort(400)

    if action == "in" and current:
        abort(409)

    if action == "out" and (
        not current or current["check_out"]
    ):
        abort(409)

    payload = {

        "uid": g.user["id"],

        "action": action,

        "day": today(),

        "nonce": secrets.token_hex(16)

    }

    return {
        "token": camera_signer().dumps(payload)
    }


# =========================================================
# SERVER-SIDE PHOTOGRAPH VALIDATION
# =========================================================

def decode_attendance_photo(value):

    prefix = "data:image/jpeg;base64,"

    if (
        not value.startswith(prefix)
        or len(value) > 2_000_000
    ):

        raise ValueError(
            "A fresh JPEG camera photo is required."
        )

    try:

        raw = base64.b64decode(
            value[len(prefix):],
            validate=True
        )

        if not raw or len(raw) > 1_500_000:

            raise ValueError(
                "Camera photo is too large or empty."
            )

        with Image.open(io.BytesIO(raw)) as img:

            if (
                img.format != "JPEG"
                or not (
                    32 <= img.width <= 2048
                    and 32 <= img.height <= 2048
                )
            ):

                raise ValueError(
                    "Invalid camera photo dimensions or format."
                )

            img.load()

            cleaned = ImageOps.exif_transpose(
                img
            ).convert("RGB")

            cleaned.thumbnail(
                (1280, 1280)
            )

            result = io.BytesIO()

            cleaned.save(
                result,
                format="JPEG",
                quality=70,
                optimize=True
            )

            return result.getvalue()

    except (
        binascii.Error,
        OSError,
        UnidentifiedImageError,
        Image.DecompressionBombError
    ) as error:

        raise ValueError(
            "Invalid camera photo."
        ) from error


# =========================================================
# PRIVATE PHOTO VIEWING - HR ONLY
# =========================================================

@app.get("/attendance/photo/<int:record_id>/<direction>")
@login_required
def attendance_photo(record_id, direction):

    require("attendance", "view")

    if direction not in {"in", "out"}:
        abort(404)

    photo = row("""

        SELECT p.jpeg, a.user_id

        FROM attendance_photos p

        JOIN attendance a
        ON a.id = p.attendance_id

        WHERE p.attendance_id = ?
        AND p.action = ?

    """, (record_id, direction))

    if not photo:
        abort(404)

    # HR can view all employee photographs.
    # Employees can only view their own photographs.

    if not admin() and photo["user_id"] != g.user["id"]:
        abort(404)

    return Response(

        photo["jpeg"],

        mimetype="image/jpeg",

        headers={

            "Content-Disposition": "inline",

            "Cache-Control": "private, no-store",

            "X-Content-Type-Options": "nosniff"

        }

    )


@app.post("/attendance/mark")
@login_required
def mark_attendance():

    require("attendance", "create")

    uid = g.user["id"]

    action = field("action")

    timestamp = now()

    day = timestamp.strftime("%Y-%m-%d")

    clock = timestamp.strftime("%H:%M:%S")

    back = url_for(
        "module_page",
        module="attendance"
    )

    if action not in {"in", "out"}:
        abort(400)

    # CHECK CAMERA SESSION AND IMAGE

    try:

        proof = camera_signer().loads(

            request.form.get(
                "camera_token",
                ""
            ),

            max_age=120

        )

        if (

            proof.get("uid") != uid

            or proof.get("action") != action

            or proof.get("day") != day

        ):

            raise ValueError(
                "Invalid camera session."
            )

        photo = decode_attendance_photo(

            request.form.get(
                "camera_photo",
                ""
            )

        )

    except (
        BadData,
        ValueError,
        TypeError,
        AttributeError
    ):

        flash(

            "A valid fresh camera photo is required. "
            "Open the camera and try again.",

            "error"

        )

        return redirect(back)

    connection = db()

    try:

        connection.execute(
            "BEGIN IMMEDIATE"
        )

        # =================================================
        # EMPLOYEE CHECK-IN
        # =================================================

        if action == "in":

            cursor = connection.execute("""

                
    INSERT INTO attendance (
        user_id,
        attendance_date,
        check_in,
        work_mode,
        entry_method
    )
    VALUES (?,?,?,?,?)
    

            """, (

                
    uid,
    day,
    clock,
    sx_work_mode(),
    "Camera"
    ))

            record_id = cursor.lastrowid

        # =================================================
        # EMPLOYEE CHECK-OUT
        # =================================================

        else:

            existing = connection.execute("""

                SELECT id
                FROM attendance
                WHERE user_id=?
                AND attendance_date=?
                AND check_in IS NOT NULL
                AND check_in!=''
                AND (
                    check_out IS NULL
                    OR check_out=''
                )

            """, (

                uid,
                day

            )).fetchone()

            if not existing:

                connection.rollback()

                flash(

                    "No active check-in found.",

                    "error"

                )

                return redirect(back)

            record_id = existing["id"]

            cursor = connection.execute("""

                UPDATE attendance
                SET check_out=?
                WHERE id=?

                AND (
                    check_out IS NULL
                    OR check_out=''
                )

            """, (

                clock,
                record_id

            ))

            if cursor.rowcount != 1:

                connection.rollback()

                flash(

                    "Attendance has changed. Refresh and try again.",

                    "error"

                )

                return redirect(back)

        # =================================================
        # STORE ATTENDANCE PHOTO
        # =================================================

        connection.execute("""

            INSERT INTO attendance_photos
            (
                attendance_id,
                action,
                jpeg,
                captured_at
            )

            VALUES (?,?,?,?)

        """, (

            record_id,

            action,

            photo,

            timestamp.strftime(
                "%Y-%m-%d %H:%M:%S"
            )

        ))

        # =================================================
        # HR AUDIT TRAIL
        # =================================================

        connection.execute("""

            INSERT INTO audit_logs
            (
                user_id,
                action,
                created_at
            )

            VALUES (?,?,?)

        """, (

            uid,

            (
                "Attendance check-in with photo"
                if action == "in"
                else "Attendance check-out with photo"
            ),

            stamp()

        ))

        connection.commit()

    except sqlite3.IntegrityError:

        connection.rollback()

        flash(

            "Attendance already recorded or has changed.",

            "error"

        )

        return redirect(back)

    except Exception:

        connection.rollback()

        raise

    if action == "in":

        flash(
            "Checked in successfully with photo."
        )

    else:

        flash(
            "Checked out successfully with photo."
        )

    return redirect(back)


# --- slh_attendance_times (app.py L30650-L30731) ---
@app.get("/working-hours/attendance-times")
@login_required
def slh_attendance_times():

    require("attendance")

    require("timesheets")

    uid = request.args.get(

        "employee",

        g.user["id"],

        type=int

    )

    if not slh_can_view_employee(uid):
        abort(403)

    work_date = request.args.get("date", "")

    try:

        slh_date.fromisoformat(work_date)

    except ValueError:

        abort(400)

    item = row("""

        SELECT
            attendance_date,
            check_in,
            check_out

        FROM attendance

        WHERE user_id=?

        AND attendance_date=?

    """, (uid, work_date))

    if not item or slh_attendance_hours(item) is None:

        return {

            "found": False,

            "message": (
                "No completed attendance record "
                "exists for this date."
            )

        }, 200, {"Cache-Control": "private, no-store"}

    end_date = work_date

    if item["check_out"] < item["check_in"]:

        end_date = (

            slh_date.fromisoformat(work_date)

            + slh_timedelta(days=1)

        ).isoformat()

    return {

        "found": True,

        "start_time": item["check_in"],

        "end_time": item["check_out"],

        "end_date": end_date

    }, 200, {"Cache-Control": "private, no-store"}


# --- fh_attendance_times (app.py L33638-L33715) ---
@app.get("/final-hours/attendance")
@login_required
def fh_attendance_times():

    require("attendance")
    require("timesheets")

    uid = request.args.get(
        "employee",
        g.user["id"],
        type=int
    )

    if not admin() and uid != g.user["id"]:

        abort(403)

    day = request.args.get("date", "")

    try:

        fh_date.fromisoformat(day)

    except ValueError:

        abort(400)

    attendance = row("""

        SELECT *

        FROM attendance

        WHERE user_id=?

        AND attendance_date=?

    """, (uid, day))

    if (
        not attendance
        or not attendance["check_in"]
        or not attendance["check_out"]
    ):

        return {

            "found": False

        }

    start = attendance["check_in"]

    end = attendance["check_out"]

    end_date = day

    if end < start:

        end_date = (

            fh_date.fromisoformat(day)

            + fh_timedelta(days=1)

        ).isoformat()

    return {

        "found": True,

        "start_time": start,

        "end_time": end,

        "end_date": end_date

    }


# --- sx_manual_attendance (app.py L44383-L44737) ---
@app.post("/attendance/manual")
@login_required
def sx_manual_attendance():

    require("attendance", "create")

    sx_csrf()

    uid = g.user["id"]

    action = request.form.get(
        "manual_action", ""
    )

    reason = request.form.get(
        "manual_reason", ""
    ).strip()

    back = url_for(
        "module_page",
        module="attendance"
    )

    if action not in ("in", "out"):
        abort(400)

    if not 5 <= len(reason) <= 2000:

        flash(
            "Please enter a valid justification.",
            "error"
        )

        return redirect(back)

    connection = db()

    try:

        connection.execute("BEGIN IMMEDIATE")

        # =============================================
        # MANUAL CHECK-IN
        # =============================================

        if action == "in":

            mode = sx_work_mode()

            day = sx_date.fromisoformat(
                request.form.get(
                    "attendance_date", ""
                )
            )

            clock = sx_time.fromisoformat(
                request.form.get(
                    "check_in", ""
                )
            )

            if clock.tzinfo is not None:
                raise ValueError("Use UAE local time.")

            checkin = sx_datetime.combine(
                day, clock
            ).replace(tzinfo=SX_TZ)

            if checkin > sx_now():

                raise ValueError(
                    "Check-in cannot be in the future."
                )

            existing = connection.execute("""

                SELECT id

                FROM attendance

                WHERE user_id=?

                AND attendance_date=?

            """, (
                uid,
                day.isoformat()
            )).fetchone()

            if existing:

                raise ValueError(
                    "Attendance already exists for this date. "
                    "Use Manual Check Out to complete it."
                )

            cursor = connection.execute("""

                INSERT INTO attendance (

                    user_id,

                    attendance_date,

                    check_in,

                    check_out,

                    work_mode,

                    entry_method,

                    manual_reason,

                    manual_submitted_at

                )

                VALUES (?,?,?,?,?,?,?,?)

            """, (

                uid,

                day.isoformat(),

                clock.isoformat(timespec="seconds"),

                None,

                mode,

                "Manual",

                "Check-in justification: " + reason,

                sx_stamp()

            ))

            record_id = cursor.lastrowid

            sx_audit(
                connection,
                f"Manual check-in #{record_id}; {mode}"
            )

            success = (
                "Manual check-in saved successfully."
            )

        # =============================================
        # MANUAL CHECK-OUT
        # =============================================

        else:

            record_id = request.form.get(
                "attendance_id",
                type=int
            )

            if not record_id:
                raise ValueError(
                    "Select an active check-in."
                )

            existing = connection.execute("""

                SELECT *

                FROM attendance

                WHERE id=?

                AND user_id=?

            """, (
                record_id,
                uid
            )).fetchone()

            if not existing:
                abort(404)

            if existing["check_out"]:

                raise ValueError(
                    "This attendance entry is already completed."
                )

            if not existing["check_in"]:

                raise ValueError(
                    "No valid check-in was found."
                )

            day = sx_date.fromisoformat(
                existing["attendance_date"]
            )

            checkin_time = sx_time.fromisoformat(
                existing["check_in"]
            )

            checkout_time = sx_time.fromisoformat(
                request.form.get(
                    "check_out", ""
                )
            )

            if checkout_time.tzinfo is not None:
                raise ValueError("Use UAE local time.")

            beginning = sx_datetime.combine(
                day,
                checkin_time
            ).replace(tzinfo=SX_TZ)

            ending = sx_datetime.combine(
                day,
                checkout_time
            ).replace(tzinfo=SX_TZ)

            if ending <= beginning:

                raise ValueError(
                    "Check-out must be after check-in."
                )

            if ending > sx_now():

                raise ValueError(
                    "Check-out cannot be in the future."
                )

            previous_reason = (
                existing["manual_reason"] or ""
            )

            combined_reason = (

                previous_reason

                + "\n\nCheck-out justification: "

                + reason

            ).strip()

            previous_method = (
                existing["entry_method"] or "Legacy"
            )

            if previous_method == "Manual":

                method = "Manual"

            elif previous_method in ("Camera", "Mixed"):

                method = "Mixed"

            else:

                method = "Manual Check-out"

            # Update the SAME attendance entry.
            # Do not create another attendance record.

            result = connection.execute("""

                UPDATE attendance

                SET

                    check_out=?,

                    entry_method=?,

                    manual_reason=?,

                    manual_submitted_at=?

                WHERE id=?

                AND user_id=?

                AND (
                    check_out IS NULL
                    OR check_out=''
                )

            """, (

                checkout_time.isoformat(
                    timespec="seconds"
                ),

                method,

                combined_reason,

                sx_stamp(),

                record_id,

                uid

            ))

            if result.rowcount != 1:

                raise ValueError(
                    "Attendance has already been completed."
                )

            sx_audit(
                connection,
                f"Manual check-out #{record_id}"
            )

            success = (
                "Manual check-out saved successfully."
            )

        connection.commit()

    except ValueError as error:

        connection.rollback()

        flash(str(error), "error")

        return redirect(back)

    except sx_sqlite.IntegrityError:

        connection.rollback()

        flash(
            "Attendance already exists for this date.",
            "error"
        )

        return redirect(back)

    except Exception:

        connection.rollback()

        raise

    flash(success)

    return redirect(back)
