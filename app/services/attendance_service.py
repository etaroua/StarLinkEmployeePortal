from datetime import (
    date as slh_date,
    datetime as slh_datetime,
    timedelta as slh_timedelta,
    datetime as fh_datetime,
    timedelta as fh_timedelta,
    date as sx_date,
)

from flask import abort, g, request

from app.core.database import rows
from app.core.permissions import admin



# --- WORKING HOURS & ATTENDANCE HELPERS 
def slh_calculate_hours(
    start_date,
    start_time,
    end_date,
    end_time
):

    try:

        beginning = slh_datetime.fromisoformat(

            str(start_date)
            + "T"
            + str(start_time)

        )

        ending = slh_datetime.fromisoformat(

            str(end_date or start_date)
            + "T"
            + str(end_time)

        )

        # Timesheet inputs must use local UAE time.

        if beginning.tzinfo or ending.tzinfo:
            raise ValueError("Invalid local time.")

        duration = (
            ending - beginning
        ).total_seconds()

        if duration <= 0:

            raise ValueError(
                "End time must be after start time. "
                "For overnight work, select the next day's date."
            )

        if duration > 86400:

            raise ValueError(
                "A single work record cannot exceed 24 hours."
            )

        hours = round(duration / 3600, 2)

        if hours <= 0:

            raise ValueError(
                "Enter a longer working period."
            )

        return hours

    except (ValueError, TypeError) as error:

        raise ValueError(str(error))


def slh_can_view_employee(uid):

    if not g.user:
        return False

    if admin():
        return True

    if uid == g.user["id"]:
        return True

    manager_check = globals().get(
        "sl_can_manage_employee"
    )

    return bool(
        manager_check
        and manager_check(uid)
    )


def slh_attendance_hours(item):

    if not item["check_in"] or not item["check_out"]:

        return None

    try:

        # Attendance currently stores one date per shift.
        # The next-day interpretation is used when checkout
        # is earlier than check-in.

        start_date = item["attendance_date"]

        end_date = start_date

        if item["check_out"] < item["check_in"]:

            end_date = (

                slh_date.fromisoformat(start_date)

                + slh_timedelta(days=1)

            ).isoformat()

        return slh_calculate_hours(

            start_date,

            item["check_in"],

            end_date,

            item["check_out"]

        )

    except (TypeError, ValueError):

        return None


# --- FINAL HOURS ATTENDANCE FORMATTER 
def fh_attendance_hours(item):

    data = dict(item)

    if not data.get("check_in"):

        return "—"

    if not data.get("check_out"):

        return "In Progress"

    try:

        day = data["attendance_date"]

        start = fh_datetime.fromisoformat(

            day + "T" + data["check_in"]

        )

        end = fh_datetime.fromisoformat(

            day + "T" + data["check_out"]

        )

        if end < start:

            end += fh_timedelta(days=1)

        seconds = int(
            (end - start).total_seconds()
        )

        hours = ((seconds + 18) // 36) / 100

        return f"{hours:.2f} hrs"

    except (ValueError, TypeError, KeyError):

        return "Review Required"


# --- WORK MODES & VALIDATION 
SX_WORK_MODES = (
    "Office",
    "WFH",
    "Site"
)


def sx_work_mode():

    mode = request.form.get(
        "work_mode", "Office"
    )

    if mode not in SX_WORK_MODES:
        abort(400)

    return mode


# --- PUBLIC HOLIDAYS CACHE 
def sx_holidays():

    if not hasattr(g, "sx_holiday_cache"):

        g.sx_holiday_cache = {
            item["holiday_date"]
            for item in rows("""
                SELECT holiday_date
                FROM sx_public_holidays
            """)
        }

    return g.sx_holiday_cache


# --- DAY TYPE & ATTENDANCE HOURS BREAKDOWN 
def sx_day_type(day):

    if day.isoformat() in sx_holidays():

        return {

            "type": "Public Holiday",

            "required": 0,

            "class": "holiday"

        }

    if day.weekday() == 6:

        return {

            "type": "Sunday",

            "required": 0,

            "class": "holiday"

        }

    return {

        "type": "Working Day",

        "required": 8,

        "class": "working"

    }


def sx_attendance_hours(item):

    data = dict(item)

    result = {

        "day_type": "Unknown",

        "day_class": "working",

        "required": "—",

        "total": "—",

        "regular": "—",

        "overtime": "—",

        "shortfall": "—",

        "has_shortfall": False

    }

    try:

        day = sx_date.fromisoformat(
            str(data["attendance_date"])
        )

        day_info = sx_day_type(day)

        required = day_info["required"]

        result.update({

            "day_type": day_info["type"],

            "day_class": day_info["class"],

            "required": f"{required:.2f} hrs"

        })

        # Do not finalize hours before check-out.

        if not data.get("check_in"):
            return result

        if not data.get("check_out"):
            return result

        hours = sx_hours_parts(

            day.isoformat(),

            data["check_in"],

            day.isoformat(),

            data["check_out"]

        )

        shortfall = max(

            0,

            required - hours["regular"]

        )

        result.update({

            "total":
                f"{hours['total']:.2f} hrs",

            "regular":
                f"{hours['regular']:.2f} hrs",

            "overtime":
                f"{hours['overtime']:.2f} hrs",

            "shortfall":
                f"{shortfall:.2f} hrs",

            "has_shortfall":
                shortfall > 0

        })

    except (
        ValueError,
        TypeError,
        KeyError,
        OverflowError
    ):

        return result

    return result
