from flask import g, url_for

from app.core.permissions import supported_actions
from app.core.utils import stamp


# --- CORE EMPLOYEE MODULES & DEFAULT WORKFLOW PERMISSIONS 
CORE_EMPLOYEE_MODULES = (

    "attendance",
    "timesheets",
    "extra-work",
    "support",
    "leaves",
    "documents",
    "tasks",
    "tickets"

)


def default_workflow_permissions():

    return {

        module: {

            "can_view": 1,

            "can_create": int(
                "create" in supported_actions(module)
            ),

            "can_edit": 0,

            "can_delete": 0

        }

        for module in CORE_EMPLOYEE_MODULES

    }


# --- INDIVIDUAL PORTAL ACCESS CONSTANTS & HELPERS 
MX_ACTIONS = ("view", "create", "edit", "delete")
MX_PREFIX = "mx:"


def mx_real_admin():
    return bool(
        g.user and g.user["role"] == "Admin"
    )


MX_PAGES = {}


def mx_add(
    key,
    label,
    endpoint,
    icon="file",
    color="purple",
    actions=("view",),
    module=None,
    administrative=False,
    company=False,
    group="Employee Workspace"
):

    MX_PAGES[key] = {
        "label": label,
        "endpoint": endpoint,
        "icon": icon,
        "color": color,
        "actions": tuple(actions),
        "module": module,
        "administrative": administrative,
        "company": company,
        "group": group
    }


def mx_configured():

    return bool(
        g.user
        and g.permissions.get("mx:configured")
    )


def mx_granted(key, action="view"):

    if not g.user:
        return False

    if mx_real_admin():
        return True

    config = MX_PAGES.get(key)

    if not config:
        return False

    # All checkbox choices can be saved.
    # Only existing backend operations are authorized.

    if action not in config["actions"]:
        return False

    permission = g.permissions.get(
        MX_PREFIX + key
    )

    if not permission:
        return False

    if not permission.get("can_view"):
        return False

    return bool(
        permission.get("can_" + action)
    )


def mx_company(key):

    if mx_real_admin():
        return True

    return bool(
        mx_granted(key)
        and g.permissions.get(
            "mx:company:" + key, {}
        ).get("can_view")
    )


def mx_write(connection, uid, key, flags):

    connection.execute("""

        INSERT INTO access_control (

            user_id,
            module,
            can_view,
            can_create,
            can_edit,
            can_delete,
            updated_by,
            updated_at

        )

        VALUES (?,?,?,?,?,?,?,?)

        ON CONFLICT(user_id,module)
        DO UPDATE SET

            can_view=excluded.can_view,
            can_create=excluded.can_create,
            can_edit=excluded.can_edit,
            can_delete=excluded.can_delete,
            updated_by=excluded.updated_by,
            updated_at=excluded.updated_at

    """, (

        uid,

        key,

        *flags,

        g.user["id"],

        stamp()

    ))


def mx_link(key, config):

    if config["endpoint"] == "module_page":

        return url_for(
            "module_page",
            module=config["module"]
        )

    if key in (
        "settings",
        "language",
        "theme",
        "date-settings"
    ):

        return url_for(
            config["endpoint"],
            section=key
        )

    return url_for(
        config["endpoint"]
    )
