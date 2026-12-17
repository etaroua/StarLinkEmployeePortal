from datetime import datetime, date, timezone, timedelta

from config import SL_UAE_TIMEZONE
from app import app


# --- DATE AND TIME 
def now():
    return datetime.now(timezone(timedelta(hours=4)))


def today():
    return now().strftime("%Y-%m-%d")


def stamp():
    return now().strftime("%Y-%m-%d %H:%M:%S")


def valid_date(value):
    try:
        date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


# --- STAR LINK UAE TIME FIX 20032003

def now():

    return datetime.now(SL_UAE_TIMEZONE)


def today():

    return now().strftime("%Y-%m-%d")


def stamp():

    return now().strftime("%Y-%m-%d %H:%M:%S")


# =========================================================
# NOTIFICATION DATE AND TIME CONVERSION
# =========================================================

def sl_uae_notification_time(item):

    value = item["created_at"]

    if not value:
        return "—"

    try:

        recorded = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        # Notifications created by SQLite triggers
        # in previous updates use UTC.

        utc_notification_types = {

            "addressed",
            "created",
            "updated",
            "deleted",
            "approval",
            "announcement",
            "registration"

        }

        if recorded.tzinfo is None:

            if item["kind"] in utc_notification_types:

                recorded = recorded.replace(
                    tzinfo=timezone.utc
                )

            else:

                # Notifications created using stamp()
                # already contain UAE local time.

                recorded = recorded.replace(
                    tzinfo=SL_UAE_TIMEZONE
                )

        local_time = recorded.astimezone(
            SL_UAE_TIMEZONE
        )

        return local_time.strftime(
            "%d %b %Y, %I:%M:%S %p"
        )

    except (ValueError, TypeError):

        return str(value)


app.jinja_env.globals.update(

    sl_uae_notification_time=sl_uae_notification_time

)