from flask import g

from app.core.database import row, rows

from app.services.employee_service import sen_can_choose

# --- ACTIVE EMPLOYEES LOOKUP 
def sen_employee_list(module):

    if not g.user:
        return []

    if not sen_can_choose(module):

        return [
            dict(g.user)
        ]

    return rows("""

        SELECT

            id,

            name,

            employee_code,

            department,

            designation

        FROM users

        WHERE status='Approved'

        ORDER BY name COLLATE NOCASE

    """)


# --- SUPPORT PEOPLE & NAME CACHE (app.py L45400-L45430) ---
def sx_support_people():

    return rows("""
        SELECT id,name,employee_code,department
        FROM users
        WHERE status='Approved'
        ORDER BY name COLLATE NOCASE
    """)


def sx_employee_name(uid):

    if not uid:
        return "Not assigned"

    if not hasattr(g, "sx_names"):

        g.sx_names = {

            str(person["id"]): person["name"]

            for person in rows("""
                SELECT id,name FROM users
            """)

        }

    return g.sx_names.get(
        str(uid),
        "Employee unavailable"
    )


# --- JOB MANAGEMENT PEOPLE LOOKUPS 
def jm_people():

    return rows("""

        SELECT id,name,designation,department

        FROM users

        WHERE status='Approved'

        ORDER BY name COLLATE NOCASE

    """)


def jm_person_name(uid):

    item = row(

        "SELECT name FROM users WHERE id=?",

        (uid,)

    )

    return item["name"] if item else "Employee unavailable"
