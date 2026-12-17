from app import app
from app.core.database import rows
from app.core.decorators import admin_required
from app.core.ui import TABLE, page


# --- TEAM CALENDAR 
@app.route("/team-calendar")
@admin_required
def calendar_page():

    events = []

    for item in rows("""
        SELECT r.*,u.name AS employee_name
        FROM employee_records r
        JOIN users u ON u.id=r.user_id
        WHERE r.module='team-calendar'
        AND r.status IN ('Approved','Completed')
    """):

        events.append({
            "date": item["record_date"],
            "name": item["employee_name"],
            "event": item["title"],
            "type": "Calendar Event"
        })

    for item in rows("""
        SELECT l.*,u.name AS employee_name
        FROM leaves l
        JOIN users u ON u.id=l.user_id
        WHERE l.status='Approved'
    """):

        events.append({
            "date": item["start_date"],
            "name": item["employee_name"],
            "event": item["leave_type"] + " to " + item["end_date"],
            "type": "Approved Leave"
        })

    for item in rows("""
        SELECT t.*,u.name AS employee_name
        FROM tasks t
        JOIN users u ON u.id=t.user_id
        WHERE deadline IS NOT NULL AND deadline!=''
    """):

        events.append({
            "date": item["deadline"],
            "name": item["employee_name"],
            "event": item["title"],
            "type": "Task Deadline"
        })

    events.sort(key=lambda item: item["date"] or "")

    return page("Team Calendar", """

    <div class="page-heading">

    <h1>Team Calendar</h1>

    <a class="btn"
    href="{{ url_for('module_page',module='team-calendar',new=1) }}">
    + Create Event
    </a>

    </div>

    """ + TABLE,
        table_title="Company Schedule",
        records=events,
        columns=[
            ("Date", "date"),
            ("Employee", "name"),
            ("Event", "event"),
            ("Type", "type")
        ]
    )
