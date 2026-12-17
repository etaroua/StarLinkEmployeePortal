# --- MODULE DEFINITIONS & FIELD REGISTRY (app.py L460-L664) ---
def F(name, label, kind="text", required=True, options=()):
    return {
        "name": name,
        "label": label,
        "kind": kind,
        "required": required,
        "options": options
    }


MODULES = {}

PRIORITIES = ["Low", "Medium", "High"]

DOCUMENT_TYPES = [
    "Passport", "Emirates ID", "Residence Visa",
    "Employment Contract", "Medical Insurance",
    "Educational Certificate", "Driving License",
    "Work Permit", "Training Certificate",
    "Company Document", "Other"
]

LEAVE_TYPES = [
    "Annual Leave", "Sick Leave",
    "Emergency Leave", "Maternity Leave",
    "Paternity Leave", "Unpaid Leave", "Other"
]

SUPPORT_TYPES = [
    "HR Assistance", "Salary Concern",
    "Employee Benefits", "Workplace Complaint",
    "Medical Insurance", "Accommodation",
    "Transportation", "IT Support", "Other"
]


def register(
    key, title, table, fields, icon, color,
    actions=("view", "create", "edit", "delete"),
    statuses=None, initial="Pending", hr_only=False
):
    MODULES[key] = {
        "title": title,
        "table": table,
        "fields": fields,
        "icon": icon,
        "color": color,
        "actions": actions,
        "statuses": statuses or [
            "Pending", "Approved",
            "Rejected", "Completed"
        ],
        "initial": initial,
        "hr_only": hr_only
    }


register(
    "documents", "Documents", "documents",
    [
        F("title", "Document Name"),
        F("category", "Document Type",
          "select", True, DOCUMENT_TYPES),
        F("expiry_date", "Expiry Date", "date", False)
    ],
    "file", "red",
    statuses=["Pending", "Verified", "Rejected"]
)

register(
    "tasks", "Tasks & To-Do", "tasks",
    [
        F("title", "Task Title"),
        F("description", "Description", "textarea", False),
        F("deadline", "Deadline", "date", False),
        F("priority", "Priority", "select", True, PRIORITIES)
    ],
    "tasks", "pink",
    statuses=["Pending", "In Progress", "Completed"]
)

register(
    "attendance", "Attendance", "attendance",
    [
        F("attendance_date", "Attendance Date", "date"),
        F("check_in", "Check In", "time"),
        F("check_out", "Check Out", "time", False)
    ],
    "clock", "teal",
    actions=("view", "create")
)

register(
    "leaves", "Vacations", "leaves",
    [
        F("leave_type", "Leave Type",
          "select", True, LEAVE_TYPES),
        F("start_date", "Start Date", "date"),
        F("end_date", "End Date", "date"),
        F("reason", "Reason", "textarea")
    ],
    "calendar", "green",
    statuses=["Pending", "Approved", "Rejected"]
)

register(
    "support", "Internal Support", "support",
    [
        F("category", "Category",
          "select", True, SUPPORT_TYPES),
        F("subject", "Subject"),
        F("message", "Description", "textarea")
    ],
    "support", "pink",
    initial="Open",
    statuses=["Open", "In Progress", "Resolved"]
)

register(
    "tickets", "Ticketing System", "tickets",
    [
        F("category", "Department", "select", True, [
            "HR", "IT", "Finance", "Operations",
            "Maintenance", "Transportation",
            "Access Request", "Employee Complaint", "Other"
        ]),
        F("subject", "Ticket Subject"),
        F("description", "Description", "textarea"),
        F("priority", "Priority", "select", True, PRIORITIES)
    ],
    "ticket", "red",
    initial="Open",
    statuses=[
        "Open", "Pending", "Approved",
        "In Progress", "Resolved", "Rejected"
    ]
)


ADVANCED = [
    ("onboarding", "Onboarding", "Onboarding Activity",
     "", "tasks", "green", False, False),

    ("timesheets", "Timesheets", "Project / Work Title",
     "Hours Worked", "clock", "teal", True, False),

    ("extra-work", "Extra Work", "Overtime Assignment",
     "Overtime Hours", "clock", "orange", True, False),

    ("assets", "Assets", "Asset Name",
     "Quantity", "box", "teal", False, False),

    ("kpi", "KPI", "KPI Name",
     "Score / 100", "target", "red", False, False),

    ("performance", "Performance", "Review Title",
     "Score / 100", "chart", "red", False, False),

    ("skills", "Skills", "Skill Name",
     "", "star", "pink", True, False),

    ("contracts", "Contracts", "Contract Reference",
     "", "file", "green", False, False),

    ("trainings", "Trainings", "Training Course",
     "Training Hours", "graduation", "teal", False, False),

    ("emergency", "Emergency Contacts", "Contact Name",
     "", "phone", "red", True, False),

    ("hr-notes", "Confidential HR Notes", "Note Title",
     "", "lock", "purple", False, True),

    ("transportation", "Transportation", "Transport Route",
     "", "bus", "teal", True, False),

    ("team-calendar", "Team Calendar", "Event Name",
     "", "calendar", "purple", False, False)
]

for key, title, label, amount, symbol, color, writable, restricted in ADVANCED:

    fields = [
        F("title", label),
        F("details", "Details", "textarea", False),
        F("record_date", "Record / Start Date", "date"),
        F("end_date", "End / Expiry Date", "date", False)
    ]

    if amount:
        fields.append(F("amount", amount, "number"))

    register(
        key, title, "employee_records",
        fields, symbol, color,
        actions=(
            ("view", "create", "edit", "delete")
            if writable else ("view",)
        ),
        hr_only=restricted,
        statuses=[
            "Pending", "Approved", "Rejected",
            "In Progress", "Completed"
        ]
    )
