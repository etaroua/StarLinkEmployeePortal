import os
import secrets
from datetime import (
    datetime as sx_datetime,
    timedelta as sx_delta,
    timezone as sx_timezone,
)

from werkzeug.security import generate_password_hash

from config import ADMIN_EMAIL
from app.core.database import db, insert, row
from app.core.modules import MODULES
from app.core.utils import stamp
from app.services.approval_service import SL_APPROVAL_MODULES
from app.services.notification_service import (
    SL_FIX_SHAREABLE,
    sl_fix_columns,
    sl_fix_table_exists,
)

# --- INIT-TIME HELPERS & CONSTANTS (app.py L29237-L29255, L44113, L44126-L44131, L47236-L47264) ---
def sl_wc_enabled(module):

    return (

        module in MODULES

        and module not in (

            "attendance",
            "documents",
            "emergency",
            "hr-notes",
            "contracts"

        )

        and not MODULES[module].get("hr_only")

    )


SX_TZ = sx_timezone(sx_delta(hours=4))


def sx_now():
    return sx_datetime.now(SX_TZ)


def sx_stamp():
    return sx_now().strftime("%Y-%m-%d %H:%M:%S")


SX_UAE_HOLIDAYS_2026 = {

    "2026-01-01": "New Year's Day",

    "2026-03-19": "Eid Al Fitr Holiday",

    "2026-03-20": "Eid Al Fitr",

    "2026-03-21": "Eid Al Fitr Holiday",

    "2026-03-22": "Eid Al Fitr Holiday",

    "2026-05-26": "Arafat Day",

    "2026-05-27": "Eid Al Adha",

    "2026-05-28": "Eid Al Adha Holiday",

    "2026-05-29": "Eid Al Adha Holiday",

    "2026-06-15": "Islamic New Year",

    "2026-08-28": "Prophet Muhammad's Birthday",

    "2026-12-02": "Eid Al Etihad",

    "2026-12-03": "Eid Al Etihad Holiday"

}


# --- init_db #1 (app.py L180-L453) ---
def init_db():

    db().execute("PRAGMA journal_mode=WAL")

    db().executescript("""

    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        employee_code TEXT,
        department TEXT,
        designation TEXT,
        phone TEXT,
        role TEXT DEFAULT 'Employee',
        status TEXT DEFAULT 'Pending',
        created_at TEXT,
        joining_date TEXT,
        must_change_password INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        category TEXT,
        filename TEXT NOT NULL,
        original_name TEXT NOT NULL,
        expiry_date TEXT,
        status TEXT DEFAULT 'Pending',
        uploaded_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        attendance_date TEXT NOT NULL,
        check_in TEXT,
        check_out TEXT,
        UNIQUE(user_id,attendance_date),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS attendance_photos (
        attendance_id INTEGER NOT NULL,
        action TEXT NOT NULL CHECK(action IN ('in','out')),
        jpeg BLOB NOT NULL,
        captured_at TEXT NOT NULL,
        PRIMARY KEY(attendance_id,action),
        FOREIGN KEY(attendance_id) REFERENCES attendance(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        deadline TEXT,
        priority TEXT DEFAULT 'Medium',
        status TEXT DEFAULT 'Pending',
        created_by INTEGER,
        created_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS leaves (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        leave_type TEXT,
        start_date TEXT,
        end_date TEXT,
        reason TEXT,
        status TEXT DEFAULT 'Pending',
        created_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS support (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        category TEXT,
        subject TEXT,
        message TEXT,
        reply TEXT,
        status TEXT DEFAULT 'Open',
        created_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        category TEXT,
        subject TEXT NOT NULL,
        description TEXT,
        priority TEXT DEFAULT 'Medium',
        status TEXT DEFAULT 'Open',
        reply TEXT,
        assigned_to TEXT,
        created_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS employee_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        module TEXT NOT NULL,
        title TEXT NOT NULL,
        details TEXT,
        record_date TEXT,
        end_date TEXT,
        amount REAL DEFAULT 0,
        status TEXT DEFAULT 'Pending',
        created_by INTEGER,
        created_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS departments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        manager TEXT,
        description TEXT
    );

    CREATE TABLE IF NOT EXISTS job_roles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT
    );

    CREATE TABLE IF NOT EXISTS employee_roles (
        user_id INTEGER PRIMARY KEY,
        role_id INTEGER,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(role_id) REFERENCES job_roles(id)
    );

    CREATE TABLE IF NOT EXISTS access_control (
        user_id INTEGER NOT NULL,
        module TEXT NOT NULL,
        can_view INTEGER DEFAULT 0,
        can_create INTEGER DEFAULT 0,
        can_edit INTEGER DEFAULT 0,
        can_delete INTEGER DEFAULT 0,
        updated_by INTEGER,
        updated_at TEXT,
        PRIMARY KEY(user_id,module),
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT,
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS approval_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        module TEXT,
        record_id INTEGER,
        employee_id INTEGER,
        decision TEXT,
        decided_by INTEGER,
        remarks TEXT,
        created_at TEXT
    );

    CREATE TABLE IF NOT EXISTS preferences (
        user_id INTEGER PRIMARY KEY,
        theme TEXT DEFAULT 'Light',
        language TEXT DEFAULT 'English',
        timezone TEXT DEFAULT 'Asia/Dubai',
        date_format TEXT DEFAULT '%d %B %Y',
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE INDEX IF NOT EXISTS idx_records_module
    ON employee_records(module,user_id);

    CREATE INDEX IF NOT EXISTS idx_attendance_date
    ON attendance(attendance_date);

    CREATE INDEX IF NOT EXISTS idx_documents_user
    ON documents(user_id);

    CREATE INDEX IF NOT EXISTS idx_tasks_user
    ON tasks(user_id);

    CREATE INDEX IF NOT EXISTS idx_tickets_user
    ON tickets(user_id);

    """)

    columns = {
        item[1]
        for item in db().execute("PRAGMA table_info(users)")
    }

    if "joining_date" not in columns:
        db().execute(
            "ALTER TABLE users ADD COLUMN joining_date TEXT"
        )

    if "must_change_password" not in columns:
        db().execute("""
            ALTER TABLE users ADD COLUMN
            must_change_password INTEGER DEFAULT 0
        """)

    for department in [
        "Human Resources", "IT", "Finance",
        "Operations", "Sales", "Marketing",
        "Administration", "Customer Service",
        "Logistics", "Transportation",
        "Security", "Other"
    ]:
        db().execute(
            "INSERT OR IGNORE INTO departments(name) VALUES (?)",
            (department,)
        )

    db().execute("""
        INSERT OR IGNORE INTO departments(name)
        SELECT DISTINCT department FROM users
        WHERE department IS NOT NULL AND department!=''
    """)

    for role_name in [
        "Employee", "Manager", "Supervisor",
        "Team Leader", "HR Officer"
    ]:
        db().execute(
            "INSERT OR IGNORE INTO job_roles(name) VALUES (?)",
            (role_name,)
        )

    db().commit()

    if not row("SELECT id FROM users WHERE role='Admin'"):

        password = os.getenv("SSCM_ADMIN_PASSWORD")

        if not password and os.getenv("RENDER") == "true":
            raise RuntimeError("Set SSCM_ADMIN_PASSWORD in Render Environment.")

        password = password or secrets.token_urlsafe(18)

        insert("users", {
            "name": "HR Administrator",
            "email": ADMIN_EMAIL,
            "password": generate_password_hash(password),
            "employee_code": "SL-HR-001",
            "department": "Human Resources",
            "designation": "HR Administrator",
            "role": "Admin",
            "status": "Approved",
            "created_at": stamp()
        })

        print("HR ADMIN ACCOUNT CREATED")
        print("Email:", ADMIN_EMAIL)
        if os.getenv("RENDER") != "true":
            print("Password:", password)

# --- init_db #2 (app.py L8835-L9061) ---
original_init_db = init_db


def init_db():

    original_init_db()

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        columns = {

            item[1]

            for item in connection.execute(
                "PRAGMA table_info(users)"
            )

        }

        for name, datatype in [

            ("project", "TEXT"),

            ("onboarded_at", "TEXT"),

            ("required_docs", "TEXT")

        ]:

            if name not in columns:

                connection.execute(

                    f"ALTER TABLE users "
                    f"ADD COLUMN {name} {datatype}"

                )

        # PROFILE PHOTOGRAPHS

        connection.execute("""

            CREATE TABLE IF NOT EXISTS profile_photos (

                user_id INTEGER PRIMARY KEY,

                jpeg BLOB NOT NULL,

                FOREIGN KEY(user_id)
                REFERENCES users(id)
                ON DELETE CASCADE

            )

        """)

        # INDIVIDUAL EMPLOYEE APPROVAL CONFIGURATION

        connection.execute("""

            CREATE TABLE IF NOT EXISTS approval_routes (

                user_id INTEGER NOT NULL,

                module TEXT NOT NULL,

                lead_id INTEGER,

                manager_id INTEGER,

                PRIMARY KEY(user_id,module),

                FOREIGN KEY(user_id)
                REFERENCES users(id),

                FOREIGN KEY(lead_id)
                REFERENCES users(id),

                FOREIGN KEY(manager_id)
                REFERENCES users(id)

            )

        """)

        # APPROVAL DECISIONS

        connection.execute("""

            CREATE TABLE IF NOT EXISTS delegated_approvals (

                module TEXT NOT NULL,

                record_id INTEGER NOT NULL,

                reviewer_id INTEGER NOT NULL,

                decided_at TEXT NOT NULL,

                PRIMARY KEY(
                    module,
                    record_id,
                    reviewer_id
                ),

                FOREIGN KEY(reviewer_id)
                REFERENCES users(id)

            )

        """)

        connection.execute("""

            CREATE INDEX IF NOT EXISTS idx_approval_lead
            ON approval_routes(lead_id)

        """)

        connection.execute("""

            CREATE INDEX IF NOT EXISTS idx_approval_manager
            ON approval_routes(manager_id)

        """)

        # When a request is edited, its previous approvals
        # must be invalidated.

        trigger_config = [

            (
                "employee_records",
                ("timesheets", "extra-work"),
                "title,details,record_date,end_date,amount,user_id"
            ),

            (
                "leaves",
                ("leaves",),
                "leave_type,start_date,end_date,reason,user_id"
            ),

            (
                "support",
                ("support",),
                "category,subject,message,user_id"
            ),

            (
                "tickets",
                ("tickets",),
                "category,subject,description,priority,user_id"
            )

        ]

        for table, modules, fields in trigger_config:

            for module in modules:

                trigger_name = module.replace("-", "_")

                predicate = (

                    f" WHEN OLD.module='{module}'"

                    if table == "employee_records"

                    else ""

                )

                connection.execute(f"""

                    CREATE TRIGGER IF NOT EXISTS
                    sl_reset_{trigger_name}

                    AFTER UPDATE OF {fields}
                    ON {table}

                    {predicate}

                    BEGIN

                        DELETE FROM delegated_approvals

                        WHERE module='{module}'

                        AND record_id=OLD.id;

                    END

                """)

                connection.execute(f"""

                    CREATE TRIGGER IF NOT EXISTS
                    sl_delete_{trigger_name}

                    AFTER DELETE ON {table}

                    {predicate}

                    BEGIN

                        DELETE FROM delegated_approvals

                        WHERE module='{module}'

                        AND record_id=OLD.id;

                    END

                """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #3 (app.py L12413-L12449) ---
_previous_profile_init = init_db


def init_db():

    _previous_profile_init()

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        columns = {

            r[1]

            for r in connection.execute(
                "PRAGMA table_info(users)"
            )

        }

        if "profile_completed_at" not in columns:

            connection.execute(
                "ALTER TABLE users "
                "ADD COLUMN profile_completed_at TEXT"
            )

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #4 (app.py L16510-L16555) ---
_identity_previous_init = init_db


def init_db():

    _identity_previous_init()

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        columns = {
            item[1]
            for item in connection.execute(
                "PRAGMA table_info(users)"
            )
        }

        for name in (

            "nationality",

            "current_address",

            "identity_profile_v2_completed_at"

        ):

            if name not in columns:

                connection.execute(

                    f"ALTER TABLE users "
                    f"ADD COLUMN {name} TEXT"

                )

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #5 (app.py L20139-L20182) ---
_previous_manager_init = init_db


def init_db():

    _previous_manager_init()

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        columns = {

            item[1]

            for item in connection.execute(

                "PRAGMA table_info(approval_routes)"

            )

        }

        if "hr_final" not in columns:

            connection.execute("""

                ALTER TABLE approval_routes

                ADD COLUMN hr_final INTEGER

                NOT NULL DEFAULT 0

            """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #6 (app.py L20328-L20451) ---
_sl_previous_init = init_db


def init_db():

    _sl_previous_init()

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        # HR-controlled eligible approvers.

        connection.execute("""

            CREATE TABLE IF NOT EXISTS
            sl_eligible_approvers (

                user_id INTEGER NOT NULL,

                module TEXT NOT NULL,

                reviewer_id INTEGER NOT NULL,

                PRIMARY KEY(
                    user_id,
                    module,
                    reviewer_id
                )

            )

        """)

        # Individual approval sequence for each request.

        connection.execute("""

            CREATE TABLE IF NOT EXISTS
            sl_request_approvers (

                module TEXT NOT NULL,

                record_id INTEGER NOT NULL,

                reviewer_id INTEGER NOT NULL,

                position INTEGER NOT NULL,

                PRIMARY KEY(
                    module,
                    record_id,
                    reviewer_id
                ),

                UNIQUE(
                    module,
                    record_id,
                    position
                )

            )

        """)

        connection.execute("""

            CREATE INDEX IF NOT EXISTS
            sl_request_reviewer_index

            ON sl_request_approvers(reviewer_id)

        """)

        # Remove routing records when a request is deleted.
        # Reset previous decisions when request details change
        # using the existing workflow's approval reset triggers.

        for module in SL_APPROVAL_MODULES:

            table = MODULES[module]["table"]

            name = module.replace("-", "_")

            predicate = (

                f" WHEN OLD.module='{module}'"

                if table == "employee_records"

                else ""

            )

            connection.execute(f"""

                CREATE TRIGGER IF NOT EXISTS
                sl_remove_reviewers_{name}

                AFTER DELETE ON {table}

                {predicate}

                BEGIN

                    DELETE FROM sl_request_approvers

                    WHERE module='{module}'

                    AND record_id=OLD.id;

                END

            """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #7 (app.py L22389-L22426) ---
_sl_nationality_previous_init = init_db


def init_db():

    _sl_nationality_previous_init()

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        connection.execute("""

            CREATE TABLE IF NOT EXISTS sl_approval_policy (

                user_id INTEGER PRIMARY KEY,

                allow_optional INTEGER NOT NULL DEFAULT 0,

                FOREIGN KEY(user_id)

                REFERENCES users(id)

                ON DELETE CASCADE

            )

        """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #8 (app.py L22953-L23499) ---
_sl_fix_previous_init = init_db


def init_db():

    _sl_fix_previous_init()

    connection = db()

    try:

        connection.execute("BEGIN IMMEDIATE")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sl_notifications (

                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                module TEXT NOT NULL,
                record_id INTEGER,
                kind TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                read_at TEXT,

                FOREIGN KEY(user_id)
                REFERENCES users(id)
                ON DELETE CASCADE

            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            sl_notifications_user_index

            ON sl_notifications(user_id, read_at, id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS
            sl_approval_notification_reads (

                user_id INTEGER NOT NULL,
                notification_key TEXT NOT NULL,
                read_at TEXT NOT NULL,

                PRIMARY KEY(
                    user_id,
                    notification_key
                )

            )
        """)

        has_recipients = sl_fix_table_exists(
            connection,
            "sl_request_recipients"
        )


        # =================================================
        # NOTIFY ALL SELECTED RECIPIENTS
        # =================================================

        if has_recipients:

            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS
                sl_notification_recipient_added

                AFTER INSERT ON sl_request_recipients

                BEGIN

                    INSERT INTO sl_notifications (

                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at

                    )

                    SELECT

                        NEW.recipient_id,
                        NEW.module,
                        NEW.record_id,
                        'addressed',
                        'A new request has been addressed to you.',
                        datetime('now')

                    FROM users

                    WHERE id=NEW.recipient_id
                    AND status='Approved';

                END
            """)


        # =================================================
        # NOTIFICATIONS ACROSS ALL RECORD MODULES
        # =================================================

        for module, config in MODULES.items():

            # Confidential HR notes remain private.

            if module == "hr-notes":
                continue

            table = config.get("table")

            if not table:
                continue

            if not sl_fix_table_exists(connection, table):
                continue

            columns = sl_fix_columns(
                connection,
                table
            )

            if not {"id", "user_id"}.issubset(columns):
                continue

            trigger_name = module.replace("-", "_")

            condition = (

                f"NEW.module='{module}'"

                if table == "employee_records"

                else "1=1"

            )

            old_condition = (

                f"OLD.module='{module}'"

                if table == "employee_records"

                else "1=1"

            )


            # =============================================
            # NEW RECORD OR TASK
            # =============================================

            connection.execute(f"""
                CREATE TRIGGER IF NOT EXISTS
                sl_notification_create_{trigger_name}

                AFTER INSERT ON {table}

                WHEN {condition}

                BEGIN

                    INSERT INTO sl_notifications (

                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at

                    )

                    SELECT

                        NEW.user_id,
                        '{module}',
                        NEW.id,
                        'created',
                        'A new record was created for your account.',
                        datetime('now')

                    FROM users

                    WHERE id=NEW.user_id
                    AND status='Approved';

                END
            """)


            # =============================================
            # INCLUDE SELECTED RECIPIENTS
            # =============================================

            extra_recipients = ""

            if (

                has_recipients
                and module in SL_FIX_SHAREABLE

            ):

                extra_recipients = f"""

                    UNION

                    SELECT recipient_id
                    FROM sl_request_recipients

                    WHERE module='{module}'
                    AND record_id=NEW.id

                    UNION

                    SELECT sender_id
                    FROM sl_request_recipients

                    WHERE module='{module}'
                    AND record_id=NEW.id

                """


            # =============================================
            # STATUS CHANGE NOTIFICATIONS
            # =============================================

            if "status" in columns:

                message = """

                    CASE

                        WHEN OLD.status IS NOT NEW.status

                        THEN 'Status changed to ' ||
                            COALESCE(NEW.status, 'Updated')

                        ELSE 'A record concerning you was updated.'

                    END

                """

            elif (

                module == "attendance"
                and "check_out" in columns

            ):

                message = """

                    CASE

                        WHEN OLD.check_out IS NOT NEW.check_out
                        AND NEW.check_out IS NOT NULL

                        THEN 'Your check-out has been recorded.'

                        ELSE 'Your attendance record was updated.'

                    END

                """

            else:

                message = (
                    "'A record concerning you was updated.'"
                )


            connection.execute(f"""
                CREATE TRIGGER IF NOT EXISTS
                sl_notification_update_{trigger_name}

                AFTER UPDATE ON {table}

                WHEN {condition}

                BEGIN

                    INSERT INTO sl_notifications (

                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at

                    )

                    SELECT

                        u.id,
                        '{module}',
                        NEW.id,
                        'updated',
                        {message},
                        datetime('now')

                    FROM users u

                    WHERE u.status='Approved'

                    AND u.id IN (

                        SELECT NEW.user_id

                        {extra_recipients}

                    );

                END
            """)


            # =============================================
            # RECORD DELETION NOTIFICATIONS
            # =============================================

            delete_recipients = ""

            if (
                has_recipients
                and module in SL_FIX_SHAREABLE
            ):

                delete_recipients = f"""

                    UNION

                    SELECT recipient_id
                    FROM sl_request_recipients

                    WHERE module='{module}'
                    AND record_id=OLD.id

                    UNION

                    SELECT sender_id
                    FROM sl_request_recipients

                    WHERE module='{module}'
                    AND record_id=OLD.id

                """

            connection.execute(f"""
                CREATE TRIGGER IF NOT EXISTS
                sl_notification_delete_{trigger_name}

                BEFORE DELETE ON {table}

                WHEN {old_condition}

                BEGIN

                    INSERT INTO sl_notifications (

                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at

                    )

                    SELECT

                        u.id,
                        '{module}',
                        OLD.id,
                        'deleted',
                        'A record concerning you was removed.',
                        datetime('now')

                    FROM users u

                    WHERE u.status='Approved'

                    AND u.id IN (

                        SELECT OLD.user_id

                        {delete_recipients}

                    );

                END
            """)


        # =================================================
        # INTERMEDIATE APPROVAL NOTIFICATIONS
        # =================================================

        if sl_fix_table_exists(
            connection,
            "approval_history"
        ):

            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS
                sl_notification_delegated_approval

                AFTER INSERT ON approval_history

                WHEN NEW.decision='Delegated Approved'
                AND NEW.module!='hr-notes'

                BEGIN

                    INSERT INTO sl_notifications (

                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at

                    )

                    SELECT

                        NEW.employee_id,
                        NEW.module,
                        NEW.record_id,
                        'approval',
                        'Your request has passed an approval stage.',
                        datetime('now')

                    FROM users

                    WHERE id=NEW.employee_id
                    AND status='Approved';

                END
            """)


        # =================================================
        # COMPANY ANNOUNCEMENTS
        # =================================================

        if sl_fix_table_exists(
            connection,
            "announcements"
        ):

            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS
                sl_notification_announcement

                AFTER INSERT ON announcements

                BEGIN

                    INSERT INTO sl_notifications (

                        user_id,
                        module,
                        record_id,
                        kind,
                        message,
                        created_at

                    )

                    SELECT

                        id,
                        'announcements',
                        NEW.id,
                        'announcement',
                        'A new company announcement is available.',
                        datetime('now')

                    FROM users

                    WHERE status='Approved';

                END
            """)


        # =================================================
        # NEW EMPLOYEE REGISTRATION ALERTS
        # =================================================

        connection.execute("""
            CREATE TRIGGER IF NOT EXISTS
            sl_notification_registration

            AFTER INSERT ON users

            WHEN NEW.status='Pending'

            BEGIN

                INSERT INTO sl_notifications (

                    user_id,
                    module,
                    record_id,
                    kind,
                    message,
                    created_at

                )

                SELECT

                    id,
                    'registration',
                    NEW.id,
                    'registration',
                    'A new employee account requires HR approval.',
                    datetime('now')

                FROM users

                WHERE role='Admin'
                AND status='Approved';

            END
        """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #9 (app.py L25947-L26019) ---
_sl_team_previous_init = init_db


def init_db():

    _sl_team_previous_init()

    connection = db()

    try:

        connection.execute("BEGIN IMMEDIATE")

        connection.execute("""

            CREATE TABLE IF NOT EXISTS sl_request_options (

                module TEXT NOT NULL,

                record_id INTEGER NOT NULL,

                require_hr INTEGER NOT NULL DEFAULT 0,

                PRIMARY KEY(module,record_id)

            )

        """)

        for module in SL_APPROVAL_MODULES:

            table = MODULES[module]["table"]

            trigger = module.replace("-", "_")

            condition = (

                f"WHEN OLD.module='{module}'"

                if table == "employee_records"

                else ""

            )

            connection.execute(f"""

                CREATE TRIGGER IF NOT EXISTS
                sl_delete_request_options_{trigger}

                AFTER DELETE ON {table}

                {condition}

                BEGIN

                    DELETE FROM sl_request_options

                    WHERE module='{module}'

                    AND record_id=OLD.id;

                END

            """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #10 (app.py L29262-L29382) ---
_sl_wc_init = init_db


def init_db():

    _sl_wc_init()

    if globals().get("CLOUD", False):

        raise RuntimeError(
            "Work completion V2 requires SQLite."
        )

    c = db()

    try:

        c.execute("BEGIN IMMEDIATE")

        c.execute("""

            CREATE TABLE IF NOT EXISTS sl_work_completion (

                module TEXT NOT NULL,

                record_id INTEGER NOT NULL,

                closed_at TEXT NOT NULL,

                closed_by INTEGER
                    REFERENCES users(id)
                    ON DELETE SET NULL,

                PRIMARY KEY(module, record_id)

            )

        """)

        c.execute("""

            CREATE TABLE IF NOT EXISTS sl_work_history (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                module TEXT NOT NULL,

                record_id INTEGER NOT NULL,

                action TEXT NOT NULL,

                actor_id INTEGER
                    REFERENCES users(id)
                    ON DELETE SET NULL,

                created_at TEXT NOT NULL

            )

        """)


        # Remove completion state if its original
        # record is permanently deleted.

        for module, config in MODULES.items():

            if not sl_wc_enabled(module):
                continue

            table = config["table"]

            name = module.replace("-", "_")

            if not all(
                x.isidentifier()
                for x in (name, table)
            ):

                raise RuntimeError(
                    "Invalid module configuration."
                )

            condition = (

                f"WHEN OLD.module='{module}'"

                if table == "employee_records"

                else ""

            )

            c.execute(f"""

                CREATE TRIGGER IF NOT EXISTS
                sl_wc_remove_{name}

                AFTER DELETE ON {table}

                {condition}

                BEGIN

                    DELETE FROM sl_work_completion

                    WHERE module='{module}'

                    AND record_id=OLD.id;

                END

            """)

        c.commit()

    except Exception:

        c.rollback()

        raise

# --- init_db #11 (app.py L30317-L30355) ---
_slh_previous_init = init_db


def init_db():

    _slh_previous_init()

    connection = db()

    try:

        columns = {

            item[1]

            for item in connection.execute(
                "PRAGMA table_info(employee_records)"
            )

        }

        for column in ("start_time", "end_time"):

            if column not in columns:

                connection.execute(

                    f"ALTER TABLE employee_records "
                    f"ADD COLUMN {column} TEXT"

                )

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #12 (app.py L32171-L32214) ---
_ah_previous_init = init_db


def init_db():

    _ah_previous_init()

    connection = db()

    try:

        if globals().get("CLOUD", False):

            for column in ("start_time", "end_time"):

                connection.execute(
                    f"ALTER TABLE employee_records "
                    f"ADD COLUMN IF NOT EXISTS {column} TEXT"
                )

        else:

            columns = {
                item[1]
                for item in connection.execute(
                    "PRAGMA table_info(employee_records)"
                )
            }

            for column in ("start_time", "end_time"):

                if column not in columns:

                    connection.execute(
                        f"ALTER TABLE employee_records "
                        f"ADD COLUMN {column} TEXT"
                    )

        connection.commit()

    except Exception:

        connection.rollback()
        raise

# --- init_db #13 (app.py L33227-L33272) ---
_fh_previous_init = init_db


def init_db():

    _fh_previous_init()

    connection = db()

    try:

        columns = {

            item[1]

            for item in connection.execute(

                "PRAGMA table_info(employee_records)"

            )

        }

        for column in (

            "start_time",
            "end_time"

        ):

            if column not in columns:

                connection.execute(

                    f"ALTER TABLE employee_records "
                    f"ADD COLUMN {column} TEXT"

                )

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #14 (app.py L40763-L40832) ---
_pc_previous_init = init_db


def init_db():

    _pc_previous_init()

    connection = db()

    connection.execute("""

        CREATE TABLE IF NOT EXISTS petty_cash_expenses (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id INTEGER NOT NULL,

            expense_date TEXT NOT NULL,

            category TEXT NOT NULL,

            description TEXT NOT NULL,

            vendor TEXT,

            reference_number TEXT,

            amount_fils INTEGER NOT NULL
                CHECK(amount_fils > 0),

            paid_by TEXT NOT NULL,

            payment_method TEXT NOT NULL,

            receipt_data BLOB,

            receipt_name TEXT,

            receipt_type TEXT,

            created_at TEXT NOT NULL,

            updated_at TEXT,

            updated_by INTEGER,

            voided_at TEXT,

            voided_by INTEGER,

            FOREIGN KEY(user_id)
                REFERENCES users(id)

        )

    """)

    connection.execute("""

        CREATE INDEX IF NOT EXISTS
        pc_expense_date_index

        ON petty_cash_expenses(
            user_id,
            expense_date
        )

    """)

    connection.commit()

# --- init_db #15 (app.py L44184-L44323) ---
_sx_previous_init = init_db


def init_db():

    _sx_previous_init()

    connection = db()

    migrations = {

        "attendance": [

            ("work_mode", "TEXT DEFAULT 'Unspecified'"),

            ("entry_method", "TEXT DEFAULT 'Legacy'"),

            ("manual_reason", "TEXT"),

            ("manual_submitted_at", "TEXT")

        ],

        "employee_records": [

            ("start_time", "TEXT"),

            ("end_time", "TEXT"),

            ("pickup_location", "TEXT"),

            ("dropoff_location", "TEXT"),

            ("trip_type", "TEXT")

        ],

        "support": [

            ("support_provider_id", "INTEGER"),

            ("support_date", "TEXT"),

            ("support_start", "TEXT"),

            ("support_end", "TEXT"),

            ("support_finished_at", "TEXT"),

            ("support_confirmed_at", "TEXT"),

            ("support_confirmed_by", "INTEGER")

        ]

    }

    try:

        for table, definitions in migrations.items():

            existing = {
                item[1]
                for item in connection.execute(
                    f"PRAGMA table_info({table})"
                )
            }

            for column, definition in definitions:

                if column not in existing:

                    connection.execute(
                        f"ALTER TABLE {table} "
                        f"ADD COLUMN {column} {definition}"
                    )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sx_public_holidays (
                holiday_date TEXT PRIMARY KEY,
                holiday_name TEXT NOT NULL,
                created_by INTEGER,
                created_at TEXT
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            sx_support_provider_index
            ON support(support_provider_id)
        """)

        # Reset support confirmation if the underlying
        # support details or assigned employee change.

        connection.execute("""
            CREATE TRIGGER IF NOT EXISTS
            sx_reset_support_confirmation

            AFTER UPDATE OF
                user_id,
                support_provider_id,
                support_date,
                support_start,
                support_end,
                subject,
                message

            ON support

            WHEN
                OLD.user_id IS NOT NEW.user_id
                OR OLD.support_provider_id
                    IS NOT NEW.support_provider_id
                OR OLD.support_date IS NOT NEW.support_date
                OR OLD.support_start IS NOT NEW.support_start
                OR OLD.support_end IS NOT NEW.support_end
                OR OLD.subject IS NOT NEW.subject
                OR OLD.message IS NOT NEW.message

            BEGIN

                UPDATE support

                SET
                    support_finished_at=NULL,
                    support_confirmed_at=NULL,
                    support_confirmed_by=NULL

                WHERE id=NEW.id;

            END
        """)

        connection.commit()

    except Exception:

        connection.rollback()
        raise

# --- init_db #16 (app.py L46727-L46892) ---
_sx2_previous_init = init_db


def init_db():

    _sx2_previous_init()

    connection = db()

    try:

        existing = {

            item[1]

            for item in connection.execute(
                "PRAGMA table_info(support)"
            )

        }

        columns = [

            ("support_decision", "TEXT"),

            ("support_decided_by", "INTEGER"),

            ("support_decided_at", "TEXT")

        ]

        for name, definition in columns:

            if name not in existing:

                connection.execute(

                    f"ALTER TABLE support "

                    f"ADD COLUMN {name} {definition}"

                )

        # Preserve existing support confirmations.

        connection.execute("""

            UPDATE support

            SET

                support_decision='Confirmed',

                support_decided_by=support_confirmed_by,

                support_decided_at=support_confirmed_at

            WHERE support_decision IS NULL

            AND support_confirmed_at IS NOT NULL

        """)

        # Reset the decision when the original support
        # details or participants have been changed.

        connection.execute("""

            CREATE TRIGGER IF NOT EXISTS
            sx2_reset_support_decision

            AFTER UPDATE OF

                user_id,

                support_provider_id,

                support_date,

                support_start,

                support_end,

                subject,

                message

            ON support

            WHEN

                OLD.user_id IS NOT NEW.user_id

                OR OLD.support_provider_id
                    IS NOT NEW.support_provider_id

                OR OLD.support_date
                    IS NOT NEW.support_date

                OR OLD.support_start
                    IS NOT NEW.support_start

                OR OLD.support_end
                    IS NOT NEW.support_end

                OR OLD.subject IS NOT NEW.subject

                OR OLD.message IS NOT NEW.message

            BEGIN

                UPDATE support

                SET

                    support_decision='Pending',

                    support_decided_by=NULL,

                    support_decided_at=NULL,

                    support_confirmed_by=NULL,

                    support_confirmed_at=NULL,

                    support_finished_at=NULL

                WHERE id=NEW.id;

            END

        """)

        # Manual check-in followed by camera checkout
        # is identified as mixed attendance.

        connection.execute("""

            CREATE TRIGGER IF NOT EXISTS
            sx2_mixed_attendance

            AFTER INSERT ON attendance_photos

            WHEN NEW.action='out'

            BEGIN

                UPDATE attendance

                SET entry_method='Mixed'

                WHERE id=NEW.attendance_id

                AND entry_method='Manual';

            END

        """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #17 (app.py L47272-L47365) ---
_sxo_previous_init = init_db


def init_db():

    _sxo_previous_init()

    connection = db()

    try:

        connection.execute("""

            CREATE TABLE IF NOT EXISTS
            sx_overtime_migrations (

                migration_name TEXT PRIMARY KEY,

                installed_at TEXT

            )

        """)

        installed = connection.execute("""

            SELECT migration_name

            FROM sx_overtime_migrations

            WHERE migration_name=?

        """, (
            "uae_private_holidays_2026",
        )).fetchone()

        if not installed:

            for holiday_date, holiday_name in (
                SX_UAE_HOLIDAYS_2026.items()
            ):

                connection.execute("""

                    INSERT OR IGNORE INTO sx_public_holidays (

                        holiday_date,

                        holiday_name,

                        created_at

                    )

                    VALUES (?,?,?)

                """, (

                    holiday_date,

                    holiday_name,

                    sx_stamp()

                ))

            connection.execute("""

                INSERT OR IGNORE INTO
                sx_overtime_migrations (

                    migration_name,

                    installed_at

                )

                VALUES (?,?)

            """, (

                "uae_private_holidays_2026",

                sx_stamp()

            ))

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #18 (app.py L48325-L48376) ---
_ts4_previous_init = init_db


def init_db():

    _ts4_previous_init()

    connection = db()

    existing = {

        item[1]

        for item in connection.execute(
            "PRAGMA table_info(employee_records)"
        )

    }

    columns = [

        ("ts4_file_data", "BLOB"),

        ("ts4_file_name", "TEXT"),

        ("ts4_file_type", "TEXT"),

        ("ts4_evidence_type", "TEXT"),

        ("ts4_uploaded_at", "TEXT"),

        ("ts4_raised_by", "INTEGER")

    ]

    try:

        for name, definition in columns:

            if name not in existing:

                connection.execute(
                    f"ALTER TABLE employee_records "
                    f"ADD COLUMN {name} {definition}"
                )

        connection.commit()

    except Exception:

        connection.rollback()
        raise

# --- init_db #19 (app.py L49966-L50002) ---
_ts5_previous_init = init_db


def init_db():

    _ts5_previous_init()

    connection = db()

    columns = {

        item[1]

        for item in connection.execute(
            "PRAGMA table_info(employee_records)"
        )

    }

    try:

        if "ts5_justification" not in columns:

            connection.execute("""

                ALTER TABLE employee_records

                ADD COLUMN ts5_justification TEXT

            """)

        connection.commit()

    except Exception:

        connection.rollback()
        raise

# --- init_db #20 (app.py L50879-L50898) ---
_ts6_previous_init = init_db

def init_db():
    _ts6_previous_init()

    connection = db()

    columns = {
        item[1] for item in connection.execute(
            "PRAGMA table_info(employee_records)"
        )
    }

    if "ts5_justification" not in columns:
        connection.execute("""
            ALTER TABLE employee_records
            ADD COLUMN ts5_justification TEXT
        """)

    connection.commit()

# --- init_db #21 (app.py L52039-L52161) ---
_jm_previous_init = init_db


def init_db():

    _jm_previous_init()

    connection = db()

    connection.executescript("""

        CREATE TABLE IF NOT EXISTS jm_projects (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            job_number TEXT UNIQUE,

            title TEXT NOT NULL,

            department TEXT NOT NULL,

            status TEXT NOT NULL,

            progress INTEGER NOT NULL DEFAULT 0,

            details_json TEXT NOT NULL,

            created_by INTEGER NOT NULL,

            created_at TEXT NOT NULL,

            updated_at TEXT,

            archived_at TEXT,

            FOREIGN KEY(created_by)
                REFERENCES users(id)

        );

        CREATE TABLE IF NOT EXISTS jm_entries (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            job_id INTEGER NOT NULL,

            section TEXT NOT NULL,

            data_json TEXT NOT NULL,

            member_id INTEGER,

            source_type TEXT,

            source_id INTEGER,

            amount_fils INTEGER DEFAULT 0,

            attachment_name TEXT,

            attachment_type TEXT,

            attachment_data BLOB,

            created_by INTEGER NOT NULL,

            created_at TEXT NOT NULL,

            updated_at TEXT,

            deleted_at TEXT,

            FOREIGN KEY(job_id)
                REFERENCES jm_projects(id),

            FOREIGN KEY(created_by)
                REFERENCES users(id)

        );

        CREATE TABLE IF NOT EXISTS jm_activity (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            job_id INTEGER NOT NULL,

            user_id INTEGER NOT NULL,

            action TEXT NOT NULL,

            created_at TEXT NOT NULL,

            FOREIGN KEY(job_id)
                REFERENCES jm_projects(id)

        );

        CREATE INDEX IF NOT EXISTS jm_entry_index

        ON jm_entries(job_id, section);

        CREATE INDEX IF NOT EXISTS jm_member_index

        ON jm_entries(member_id, job_id);

        CREATE UNIQUE INDEX IF NOT EXISTS jm_unique_link

        ON jm_entries(source_type, source_id)

        WHERE source_id IS NOT NULL
        AND deleted_at IS NULL;

        CREATE UNIQUE INDEX IF NOT EXISTS jm_unique_member

        ON jm_entries(job_id, member_id)

        WHERE section='employees'
        AND member_id IS NOT NULL
        AND deleted_at IS NULL;

    """)

    connection.commit()

# --- init_db #22 (app.py L58159-L58246) ---
_nt3_previous_init = init_db


def init_db():

    _nt3_previous_init()

    connection = db()

    try:

        columns = {
            item[1]
            for item in connection.execute(
                "PRAGMA table_info(sl_notifications)"
            )
        }

        for name, kind in (

            ("nt3_sender_id", "INTEGER"),

            ("nt3_sender_name", "TEXT"),

            ("nt3_document_title", "TEXT")

        ):

            if name not in columns:

                connection.execute(
                    f"ALTER TABLE sl_notifications "
                    f"ADD COLUMN {name} {kind}"
                )

        connection.execute("""

            CREATE TRIGGER IF NOT EXISTS
            nt3_capture_notification_details

            AFTER INSERT ON sl_notifications

            BEGIN

                UPDATE sl_notifications

                SET

                    nt3_sender_id =
                        nt3_current_actor(),

                    nt3_sender_name = (

                        SELECT name

                        FROM users

                        WHERE id=nt3_current_actor()

                    ),

                    nt3_document_title = (

                        SELECT title

                        FROM documents

                        WHERE id=NEW.record_id

                        AND NEW.module='documents'

                        AND user_id=NEW.user_id

                    )

                WHERE id=NEW.id;

            END

        """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

# --- init_db #23 (app.py L68216-L68337) ---
_po_previous_init = init_db


def init_db():

    _po_previous_init()

    connection = db()

    connection.execute("""

        CREATE TABLE IF NOT EXISTS star_purchase_orders (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id INTEGER NOT NULL,

            order_date TEXT NOT NULL,

            job_number TEXT NOT NULL,

            project_name TEXT,

            supplier TEXT NOT NULL,

            supplier_email TEXT,

            supplier_phone TEXT,

            supplier_address TEXT,

            quotation_reference TEXT,

            delivery_date TEXT,

            delivery_location TEXT,

            payment_terms TEXT,

            notes TEXT,

            subtotal_fils INTEGER NOT NULL,

            vat_rate TEXT NOT NULL,

            vat_fils INTEGER NOT NULL,

            total_fils INTEGER NOT NULL,

            status TEXT NOT NULL DEFAULT 'Draft',

            created_at TEXT NOT NULL,

            updated_at TEXT,

            approved_by INTEGER,

            approved_at TEXT,

            archived_at TEXT,

            FOREIGN KEY(user_id) REFERENCES users(id)

        )

    """)

    connection.execute("""

        CREATE TABLE IF NOT EXISTS star_purchase_order_items (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            po_id INTEGER NOT NULL,

            description TEXT NOT NULL,

            quantity TEXT NOT NULL,

            unit TEXT,

            unit_price_fils INTEGER NOT NULL,

            total_fils INTEGER NOT NULL,

            FOREIGN KEY(po_id)

                REFERENCES star_purchase_orders(id)

                ON DELETE CASCADE

        )

    """)

    connection.execute("""

        CREATE TABLE IF NOT EXISTS star_purchase_order_history (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            po_id INTEGER NOT NULL,

            actor_id INTEGER NOT NULL,

            action TEXT NOT NULL,

            created_at TEXT NOT NULL

        )

    """)

    connection.execute("""

        CREATE INDEX IF NOT EXISTS star_po_owner_index

        ON star_purchase_orders(user_id, order_date)

    """)

    connection.commit()
