import calendar as slcr_calendar
from datetime import (
    date as slcr_date,
    datetime as slcr_datetime,
    timezone as slcr_timezone,
    timedelta as slcr_timedelta
)

from flask import request

from app import app
from app.core.decorators import login_required
from app.core.permissions import require
from app.core.ui import page
from app.models.employee_record import module_rows
from app.models.leave import slcr_status


# --- MONTHLY VACATION CALENDAR (app.py L36294-L36939) ---
@app.get("/vacation-calendar")
@login_required
def slcr_vacation_calendar():

    require("leaves")

    current_date = slcr_datetime.now(
        slcr_timezone(slh_delta := slcr_timedelta(hours=4))
    ).date()

    selected_month = request.args.get(
        "month",
        current_date.strftime("%Y-%m")
    )

    try:

        month_start = slcr_date.fromisoformat(
            selected_month + "-01"
        )

        if not 1901 <= month_start.year <= 9998:
            raise ValueError()

    except ValueError:

        month_start = current_date.replace(day=1)

    year = month_start.year
    month = month_start.month

    selected_month = month_start.strftime("%Y-%m")

    last_day = slcr_calendar.monthrange(
        year, month
    )[1]

    month_end = slcr_date(
        year, month, last_day
    )

    previous_month = (
        month_start - slcr_timedelta(days=1)
    ).strftime("%Y-%m")

    next_month = (
        month_end + slcr_timedelta(days=1)
    ).strftime("%Y-%m")

    status_filter = request.args.get(
        "status", "all"
    )

    if status_filter not in (
        "all", "pending", "approved",
        "rejected", "other"
    ):
        status_filter = "all"

    employee_filter = request.args.get(
        "employee", type=int
    )

    # Reuse the existing authorized records query.
    # No unrestricted employee data is exposed.

    authorized_records = [
        dict(item)
        for item in module_rows("leaves")
    ]

    employee_options = {}

    for item in authorized_records:

        employee_options[item["user_id"]] = (
            item["employee_name"]
        )

    employee_options = sorted(
        employee_options.items(),
        key=lambda item: item[1].lower()
    )

    monthly_records = []

    day_records = {
        day: []
        for day in range(1, last_day + 1)
    }

    counts = {
        "pending": 0,
        "approved": 0,
        "rejected": 0,
        "other": 0
    }

    # =================================================
    # FIND ALL VACATIONS OVERLAPPING THIS MONTH
    # =================================================

    for item in authorized_records:

        if (
            employee_filter is not None
            and item["user_id"] != employee_filter
        ):
            continue

        try:

            start = slcr_date.fromisoformat(
                str(item["start_date"])
            )

            end = slcr_date.fromisoformat(
                str(item["end_date"])
            )

        except (ValueError, TypeError):
            continue

        if end < start:
            continue

        if start > month_end or end < month_start:
            continue

        category = slcr_status(item["status"])

        counts[category] += 1

        if (
            status_filter != "all"
            and status_filter != category
        ):
            continue

        visible_start = max(
            start, month_start
        )

        visible_end = min(
            end, month_end
        )

        item["category"] = category

        item["total_days"] = (
            end - start
        ).days + 1

        item["month_days"] = (
            visible_end - visible_start
        ).days + 1

        monthly_records.append(item)

        day = visible_start

        while day <= visible_end:

            day_records[day.day].append(item)

            day += slcr_timedelta(days=1)

    monthly_records.sort(
        key=lambda item: (
            item["start_date"],
            item["employee_name"]
        )
    )

    weeks = slcr_calendar.Calendar(
        firstweekday=0
    ).monthdayscalendar(year, month)

    calendar_weeks = []

    for week in weeks:

        calendar_weeks.append([

            {
                "day": day,

                "events": day_records.get(
                    day, []
                ),

                "today": (
                    day != 0
                    and slcr_date(year, month, day)
                    == current_date
                )
            }

            for day in week

        ])

    return page(

        "Vacation Calendar",

        """

        <div class="slcr-page">

            <div class="slcr-heading">

                <div>

                    <h1>Vacation Calendar</h1>

                    <p class="muted">
                        Monthly employee vacation overview.
                    </p>

                </div>

                <a class="btn btn-purple"
                   href="{{ url_for(
                       'module_page',
                       module='leaves',
                       new=1
                   ) }}">

                    View Vacation Requests

                </a>

            </div>


            <!-- MONTHLY SUMMARY -->

            <div class="slcr-stats">

                <div class="slcr-stat pending">

                    <span>Applied / Pending</span>

                    <strong>{{ counts.pending }}</strong>

                    <small>Vacation requests</small>

                </div>

                <div class="slcr-stat approved">

                    <span>Approved</span>

                    <strong>{{ counts.approved }}</strong>

                    <small>Vacation requests</small>

                </div>

                <div class="slcr-stat rejected">

                    <span>Rejected</span>

                    <strong>{{ counts.rejected }}</strong>

                    <small>Vacation requests</small>

                </div>

            </div>


            <!-- CALENDAR FILTERS -->

            <div class="card">

                <form method="get">

                    <div class="slcr-filters">

                        <div>

                            <label>Month</label>

                            <input
                                type="month"
                                name="month"
                                value="{{ selected_month }}"
                                min="1901-01"
                                max="9998-12"
                                required
                            >

                        </div>

                        <div>

                            <label>Employee</label>

                            <select name="employee">

                                <option value="">
                                    All Accessible Employees
                                </option>

                                {% for uid,name in employee_options %}

                                <option
                                    value="{{ uid }}"
                                    {{ 'selected'
                                       if employee_filter == uid
                                       else '' }}
                                >

                                    {{ name }}

                                </option>

                                {% endfor %}

                            </select>

                        </div>

                        <div>

                            <label>Vacation Status</label>

                            <select name="status">

                                {% for value,label in [

                                    ('all','All Statuses'),

                                    ('pending','Applied / Pending'),

                                    ('approved','Approved'),

                                    ('rejected','Rejected'),

                                    ('other','Other Statuses')

                                ] %}

                                <option
                                    value="{{ value }}"
                                    {{ 'selected'
                                       if status_filter == value
                                       else '' }}
                                >

                                    {{ label }}

                                </option>

                                {% endfor %}

                            </select>

                        </div>

                        <button class="btn btn-purple">

                            Apply Filters

                        </button>

                    </div>

                </form>

            </div>


            <!-- MONTHLY CALENDAR -->

            <div class="card">

                <div class="slcr-navigation">

                    <a class="btn btn-light"
                       href="{{ url_for(
                           'slcr_vacation_calendar',
                           month=previous_month,
                           employee=employee_filter,
                           status=status_filter
                       ) }}">

                        &#10094; Previous

                    </a>

                    <h2>{{ month_label }}</h2>

                    <a class="btn btn-light"
                       href="{{ url_for(
                           'slcr_vacation_calendar',
                           month=next_month,
                           employee=employee_filter,
                           status=status_filter
                       ) }}">

                        Next &#10095;

                    </a>

                </div>


                <div class="slcr-legend">

                    <span>
                        <i class="pending"></i>
                        Applied / Pending
                    </span>

                    <span>
                        <i class="approved"></i>
                        Approved
                    </span>

                    <span>
                        <i class="rejected"></i>
                        Rejected
                    </span>

                    <span>
                        <i class="other"></i>
                        Other
                    </span>

                </div>


                <div class="slcr-calendar-scroll">

                    <div class="slcr-calendar">

                        {% for day in [

                            'Monday',
                            'Tuesday',
                            'Wednesday',
                            'Thursday',
                            'Friday',
                            'Saturday',
                            'Sunday'

                        ] %}

                        <div class="slcr-weekday">

                            {{ day }}

                        </div>

                        {% endfor %}


                        {% for week in calendar_weeks %}

                            {% for cell in week %}

                                <div class="slcr-day
                                    {{ 'empty-day'
                                       if not cell.day
                                       else '' }}
                                    {{ 'today'
                                       if cell.today
                                       else '' }}">

                                    {% if cell.day %}

                                        <div class="slcr-day-number">

                                            {{ cell.day }}

                                        </div>

                                        {% for event in cell.events %}

                                            <div class="slcr-event
                                                {{ event.category }}">

                                                <strong>

                                                    {{ event.employee_name }}

                                                </strong>

                                                <small>

                                                    {{ event.leave_type
                                                       or 'Vacation' }}

                                                </small>

                                                <small>

                                                    {{ event.status }}

                                                </small>

                                            </div>

                                        {% endfor %}

                                    {% endif %}

                                </div>

                            {% endfor %}

                        {% endfor %}

                    </div>

                </div>

            </div>


            <!-- MONTHLY VACATION REPORT -->

            <div class="card">

                <div class="toolbar">

                    <h2>Monthly Vacation Records</h2>

                </div>

                <div class="table-wrap">

                    <table class="slcr-report-table">

                        <thead>

                            <tr>

                                <th>Employee</th>

                                <th>Vacation Type</th>

                                <th>Start Date</th>

                                <th>End Date</th>

                                <th>Total Days</th>

                                <th>Days This Month</th>

                                <th>Status</th>

                                <th>Applied At (UAE)</th>

                            </tr>

                        </thead>

                        <tbody>

                            {% for item in monthly_records %}

                            <tr>

                                <td>{{ item.employee_name }}</td>

                                <td>{{ item.leave_type or '—' }}</td>

                                <td>{{ item.start_date }}</td>

                                <td>{{ item.end_date }}</td>

                                <td>{{ item.total_days }}</td>

                                <td>{{ item.month_days }}</td>

                                <td>

                                    <span class="slcr-status
                                        {{ item.category }}">

                                        {{ item.status }}

                                    </span>

                                </td>

                                <td>

                                    {{ item.created_at or 'Not recorded' }}

                                </td>

                            </tr>

                            {% else %}

                            <tr>

                                <td colspan="8">

                                    No vacation records found
                                    for this month.

                                </td>

                            </tr>

                            {% endfor %}

                        </tbody>

                    </table>

                </div>

            </div>

        </div>

        """,

        month_label=month_start.strftime("%B %Y"),

        selected_month=selected_month,

        previous_month=previous_month,

        next_month=next_month,

        employee_filter=employee_filter,

        status_filter=status_filter,

        employee_options=employee_options,

        calendar_weeks=calendar_weeks,

        monthly_records=monthly_records,

        counts=counts

    )
