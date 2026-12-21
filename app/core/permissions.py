from flask import abort, g, request

from app import app
from app.core.database import db
from app.core.modules import MODULES
from app.core.security import csrf
from app.core.utils import stamp


# --- HR PERMISSION SYSTEM 
PERMISSION_NAMES = {
    key: config["title"]
    for key, config in MODULES.items()
    if not config["hr_only"]
}

PERMISSION_NAMES.update({
    "profile": "My Profile",
    "settings": "Personal Settings",
    "timeline": "Employee Timeline",
    "announcements": "Company Communication",
    "scores": "Score Breakdown",
    "work-hours": "Work Hours",
    "task-performance": "Task Performance"
})

ACTION_COLUMNS = {
    "view": "can_view",
    "create": "can_create",
    "edit": "can_edit",
    "delete": "can_delete"
}




def supported_actions(module):

    # STAR LINK HR PERMISSIONS V3

    if module in MODULES:

        if MODULES[module]["hr_only"]:
            return ()

        return (
            "view",
            "create",
            "edit",
            "delete"
        )

    if module in {"profile", "settings"}:

        return ("view", "edit")

    return ("view",)


def admin():
    return bool(g.user and g.user["role"] == "Admin")


def allowed(module, action="view"):

    if not g.user or action not in ACTION_COLUMNS:
        return False

    if admin():
        return True

    if module not in PERMISSION_NAMES:
        return False

    if action not in supported_actions(module):
        return False

    permission = g.permissions.get(module)

    if not permission or not permission["can_view"]:
        return False

    return bool(permission[ACTION_COLUMNS[action]])


def require(module, action="view"):

    if not allowed(module, action):
        abort(403)


# --- SAVE PERMISSIONS 
def save_permissions(uid, connection=None):

    connection = connection or db()

    for module in PERMISSION_NAMES:

        supported = supported_actions(module)

        # The permission_matrix form names its controls with the action first:
        # view_<module>, create_<module>, edit_<module>, delete_<module>.
        # Keep the parser aligned with those names or every save silently
        # persists the employee with no access.
        view = request.form.get("view_" + module) == "1"

        flags = [
            int(
                view
                and action in supported
                and request.form.get(action + "_" + module) == "1"
            )
            for action in ["create", "edit", "delete"]
        ]

        connection.execute("""

            INSERT INTO access_control
            (
                user_id,module,can_view,can_create,
                can_edit,can_delete,updated_by,updated_at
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
            uid, module, int(view),
            *flags, g.user["id"], stamp()
        ))


# --- JINJA PERMISSION & CSRF GLOBALS 
app.jinja_env.globals.update(
    csrf=csrf,
    admin=admin,
    allowed=allowed,
    supported_actions=supported_actions
)
