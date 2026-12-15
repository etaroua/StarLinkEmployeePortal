import calendar as svc_calendar

from datetime import (
    datetime as slo_datetime,
    timedelta as slo_timedelta,
    timezone as slo_timezone
)

from flask import g

from app.core.database import db


# --- LEAVE_TYPES 
LEAVE_TYPES = [
    "Annual Leave", "Sick Leave",
    "Emergency Leave", "Maternity Leave",
    "Paternity Leave", "Unpaid Leave", "Other"
]


# --- slcr_status 
def slcr_status(status):

    value = str(status or "").strip().lower()

    if value == "approved":
        return "approved"

    if value == "rejected":
        return "rejected"

    if value in (
        "pending",
        "applied",
        "open",
        "in progress",
        "submitted"
    ):
        return "pending"

    return "other"


# --- VACATION DAY CALCULATION 
def svc_count_days(start, end, mode="calendar"):

    if end < start:
        return 0

    total = (end - start).days + 1

    if mode == "working":

        weeks, remaining = divmod(total, 7)

        return weeks * 5 + sum(

            (start.weekday() + offset) % 7 < 5

            for offset in range(remaining)

        )

    return total


# =====================================================
# ACCURATE MONTHLY VACATION DAYS
# =====================================================

def svc_month_days(start, end, month_start, mode):

    last_day = svc_calendar.monthrange(

        month_start.year,

        month_start.month

    )[1]

    month_end = month_start.replace(
        day=last_day
    )

    actual_start = max(
        start, month_start
    )

    actual_end = min(
        end, month_end
    )

    return svc_count_days(

        actual_start,

        actual_end,

        mode

    )


# --- LEAVE ENTITLEMENT HELPERS 
SLO_TZ = slo_timezone(slo_timedelta(hours=4))


# =========================================================
# CURRENT UAE DATE
# =========================================================

def slo_today():
    return slo_datetime.now(SLO_TZ).date()


# --- slo_get_entitlement & slo_leave_dates 
def slo_get_entitlement():

    exists = db().execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = 'sl_ai_leave_entitlements'
    """).fetchone()

    if not exists:
        return None

    today = slo_today().isoformat()

    return db().execute("""
        SELECT allocated_days,
               period_start,
               period_end,
               count_mode
        FROM sl_ai_leave_entitlements
        WHERE user_id = ?
        AND period_start <= ?
        AND period_end >= ?
    """, (
        g.user["id"],
        today,
        today
    )).fetchone()


# =========================================================
# ACCURATE LEAVE DATE CALCULATION
# =========================================================

def slo_leave_dates(start, end, mode):

    dates = set()
    current = start

    while current <= end:

        if mode == "calendar" or current.weekday() < 5:
            dates.add(current)

        current += slo_timedelta(days=1)

    return dates
