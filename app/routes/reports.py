import csv
import io

from flask import Response, abort, g

from app import app
from app.core.database import count, db, row, rows
from app.core.decorators import admin_required, login_required
from app.core.modules import MODULES
from app.core.permissions import admin, require
from app.core.security import audit
from app.core.ui import page, table_page
from app.core.utils import today
from app.models.user import staff_list


# --- HR ANALYTICS 
@app.route("/HRAnalytics")
@admin_required
def analytics():

    employees = count("""
        SELECT COUNT(*) FROM users
        WHERE role='Employee' AND status='Approved'
    """)

    present = count("""
        SELECT COUNT(*) FROM attendance a
        JOIN users u ON u.id=a.user_id
        WHERE a.attendance_date=?
        AND u.status='Approved'
        AND u.role='Employee'
    """, (today(),))

    task_total = count("SELECT COUNT(*) FROM tasks")

    task_completed = count("""
        SELECT COUNT(*) FROM tasks
        WHERE status='Completed'
    """)

    completion = (
        round(task_completed / task_total * 100, 1)
        if task_total else 0
    )

    departments_data = rows("""
        SELECT department,COUNT(*) AS total
        FROM users
        WHERE role='Employee' AND status='Approved'
        GROUP BY department
        ORDER BY total DESC
    """)

    statistics = [
        ("Active Employees", employees),
        ("Present Today", present),
        ("Not Checked In", employees - present),
        ("Task Completion", str(completion) + "%")
    ]

    return page("HR Analytics", """
    <style>
      .analytics{max-width:1200px;margin:0 auto}.analytics-head{margin:8px 0 22px}.analytics-head h1{font-size:28px;margin:0 0 6px}.analytics-head p{margin:0;color:#667085}.analytics-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:20px 0}.analytics-kpi,.analytics-panel{background:#fff;border:1px solid #e5e7eb;border-radius:12px;box-shadow:0 2px 8px #10182808}.analytics-kpi{padding:20px}.analytics-kpi label{font-size:13px;color:#667085}.analytics-kpi strong{display:block;font-size:30px;margin-top:8px}.analytics-panels{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.analytics-panel{padding:22px}.analytics-panel h2{font-size:16px;margin:0 0 16px}.analytics-dept{padding:12px 0;border-bottom:1px solid #e5e7eb}.analytics-dept:last-child{border:0}.analytics-dept-head{display:flex;justify-content:space-between;margin-bottom:8px}.analytics-track{height:8px;background:#eef0f3;border-radius:99px;overflow:hidden}.analytics-fill{height:100%;background:#493669;border-radius:99px}.analytics-big{font-size:34px;font-weight:750;margin:8px 0}.analytics-note{color:#667085}@media(max-width:760px){.analytics-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.analytics-panels{grid-template-columns:1fr}}
    </style><main class="analytics"><header class="analytics-head"><h1>HR Analytics Dashboard</h1><p>Live company statistics.</p></header>
      <section class="analytics-kpis">{% for label,value in statistics %}<article class="analytics-kpi"><label>{{ label }}</label><strong>{{ value }}</strong></article>{% endfor %}</section>
      <section class="analytics-panels"><article class="analytics-panel"><h2>Employees by Department</h2>{% for item in departments_data %}<div class="analytics-dept"><div class="analytics-dept-head"><strong>{{ item.department or 'Unassigned' }}</strong><span>{{ item.total }}</span></div><div class="analytics-track"><div class="analytics-fill" style="width:{{ item.total/employees*100 if employees else 0 }}%"></div></div></div>{% else %}<p class="analytics-note">No employees registered.</p>{% endfor %}</article>
      <article class="analytics-panel"><h2>Task Completion</h2><div class="analytics-big">{{ completion }}%</div><p class="analytics-note">{{ task_completed }} of {{ task_total }} tasks completed.</p><div class="analytics-track"><div class="analytics-fill" style="width:{{ completion }}%"></div></div></article></section></main>
    """, employees=employees, statistics=statistics, departments_data=departments_data, completion=completion, task_total=task_total, task_completed=task_completed)


# --- PERFORMANCE DATA & SCORES 
def performance_data():

    sql = """
        SELECT id,name,department FROM users
        WHERE role='Employee' AND status='Approved'
    """

    args = []

    if not admin():

        sql += " AND id=?"
        args.append(g.user["id"])

    result = []

    for employee in rows(sql, args):

        uid = employee["id"]

        total = count("""
            SELECT COUNT(*) FROM tasks WHERE user_id=?
        """, (uid,))

        completed = count("""
            SELECT COUNT(*) FROM tasks
            WHERE user_id=? AND status='Completed'
        """, (uid,))

        task_score = (
            round(completed / total * 100, 1)
            if total else None
        )

        kpi = row("""
            SELECT AVG(amount) AS score
            FROM employee_records
            WHERE user_id=? AND module='kpi'
            AND status IN ('Approved','Completed')
        """, (uid,))["score"]

        review = row("""
            SELECT AVG(amount) AS score
            FROM employee_records
            WHERE user_id=? AND module='performance'
            AND status IN ('Approved','Completed')
        """, (uid,))["score"]

        overall = None

        if all(x is not None for x in [
            task_score, kpi, review
        ]):

            overall = round(
                task_score * .30 + kpi * .30 + review * .40,
                1
            )

        result.append({
            "employee_name": employee["name"],
            "department": employee["department"],
            "total": total,
            "completed": completed,
            "task_score": task_score,
            "kpi": round(kpi, 1) if kpi is not None else None,
            "review": round(review, 1) if review is not None else None,
            "overall": overall
        })

    return result


@app.route("/EmployeeScoreBreakdown")
@login_required
def scores():

    for module in ["scores", "tasks", "kpi", "performance"]:
        require(module)

    return table_page(
        "Employee Score Breakdown",
        performance_data(),
        [
            ("Employee", "employee_name"),
            ("Department", "department"),
            ("Task Score", "task_score"),
            ("KPI", "kpi"),
            ("HR Review", "review"),
            ("Overall / 100", "overall")
        ],
        "30% task completion, 30% KPI and 40% HR review. "
        "All components must be available to calculate an overall score."
    )


# --- WORK HOURS 
@app.route("/work-hours")
@login_required
def work_hours():

    for module in [
        "work-hours", "attendance", "timesheets", "extra-work"
    ]:
        require(module)

    employees = staff_list() if admin() else [g.user]

    result = []

    for employee in employees:

        uid = employee["id"]

        hours = row("""
            SELECT COALESCE(SUM(
                (
                    julianday(attendance_date || ' ' || check_out)
                    -
                    julianday(attendance_date || ' ' || check_in)
                )*24
            ),0) AS hours
            FROM attendance
            WHERE user_id=?
            AND check_out IS NOT NULL
            AND check_out!=''
            AND check_out>=check_in
        """, (uid,))["hours"]

        timesheets = row("""
            SELECT COALESCE(SUM(amount),0) AS hours
            FROM employee_records
            WHERE user_id=? AND module='timesheets'
            AND status IN ('Approved','Completed')
        """, (uid,))["hours"]

        overtime = row("""
            SELECT COALESCE(SUM(amount),0) AS hours
            FROM employee_records
            WHERE user_id=? AND module='extra-work'
            AND status IN ('Approved','Completed')
        """, (uid,))["hours"]

        result.append({
            "name": employee["name"],
            "attendance": round(hours, 2),
            "timesheets": round(timesheets, 2),
            "overtime": round(overtime, 2)
        })

    return table_page(
        "Work Hours",
        result,
        [
            ("Employee", "name"),
            ("Attendance Hours", "attendance"),
            ("Approved Timesheets", "timesheets"),
            ("Approved Overtime", "overtime")
        ],
        "Hours are reported separately to avoid double counting."
    )


# --- REPORTS AND CSV EXPORT 
REPORTS = {

    "employees": (
        "Employee Directory",
        """
        SELECT name,email,employee_code,department,
        designation,joining_date,status
        FROM users WHERE role='Employee'
        """
    ),

    "attendance": (
        "Attendance Report",
        """
        SELECT u.name AS employee,
        a.attendance_date,a.check_in,a.check_out
        FROM attendance a
        JOIN users u ON u.id=a.user_id
        """
    ),

    "documents": (
        "Document Report",
        """
        SELECT u.name AS employee,
        d.title,d.category,d.expiry_date,d.status
        FROM documents d
        JOIN users u ON u.id=d.user_id
        """
    ),

    "tasks": (
        "Task Report",
        """
        SELECT u.name AS employee,
        t.title,t.deadline,t.priority,t.status
        FROM tasks t
        JOIN users u ON u.id=t.user_id
        """
    ),

    "leaves": (
        "Vacation Report",
        """
        SELECT u.name AS employee,
        l.leave_type,l.start_date,l.end_date,l.status
        FROM leaves l
        JOIN users u ON u.id=l.user_id
        """
    ),

    "tickets": (
        "Ticket Report",
        """
        SELECT u.name AS employee,
        t.subject,t.category,t.priority,t.status
        FROM tickets t
        JOIN users u ON u.id=t.user_id
        """
    )

}

for module in [
    "timesheets", "extra-work", "performance",
    "kpi", "assets", "trainings",
    "transportation", "contracts", "onboarding"
]:

    REPORTS[module] = (
        MODULES[module]["title"] + " Report",
        """
        SELECT u.name AS employee,
        r.title,r.record_date,r.end_date,r.amount,r.status
        FROM employee_records r
        JOIN users u ON u.id=r.user_id
        WHERE r.module='""" + module + """'
        """
    )


@app.route("/AdvancedReports")
@admin_required
def reports():

    return page("Reports", """
    <style>
      .reports{max-width:1200px;margin:0 auto}.reports-head{margin:8px 0 22px}.reports-head h1{font-size:28px;margin:0 0 6px}.reports-head p{margin:0;color:#667085}.reports-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}.report-card{display:flex;align-items:center;gap:13px;min-height:82px;padding:16px;background:#fff;border:1px solid #e5e7eb;border-radius:12px;color:#111;text-decoration:none;box-shadow:0 2px 8px #10182808;transition:.15s}.report-card:hover{transform:translateY(-2px);box-shadow:0 8px 18px #10182812;text-decoration:none;border-color:#cbd5e1}.report-icon{width:42px;height:42px;display:grid;place-items:center;background:#f1eff7;color:#493669;border-radius:11px;flex:none}.report-icon svg{width:20px;height:20px}.report-copy{flex:1}.report-copy strong,.report-copy small{display:block}.report-copy small{margin-top:5px;color:#667085}.report-arrow{font-size:18px;color:#667085}
    </style><main class="reports"><header class="reports-head"><h1>Company Reports</h1><p>Download company reports compatible with Microsoft Excel.</p></header><section class="reports-grid">{% for key,config in reports_data.items() %}<a class="report-card" href="{{ url_for('download_report',report_type=key) }}"><span class="report-icon">{{ icon('file') }}</span><span class="report-copy"><strong>{{ config[0] }}</strong><small>Download CSV</small></span><span class="report-arrow">↓</span></a>{% endfor %}</section></main>
    """, reports_data=REPORTS)


def csv_safe(value):

    if value is None:
        return ""

    if isinstance(value, str):

        if value.lstrip().startswith(
            ("=", "+", "-", "@")
        ) or value.startswith(("\t", "\r", "\n")):

            return "'" + value

    return value


@app.route("/report/<report_type>/download")
@admin_required
def download_report(report_type):

    config = REPORTS.get(report_type)

    if not config:
        abort(404)

    cursor = db().execute(config[1])

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        column[0] for column in cursor.description
    ])

    for item in cursor.fetchall():

        writer.writerow([
            csv_safe(value) for value in item
        ])

    audit(f"Exported report: {report_type}")

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            f"attachment; filename=star_link_{report_type}.csv"
        }
    )
