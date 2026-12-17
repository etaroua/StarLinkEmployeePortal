from flask import abort, flash, g, redirect, request, url_for

from app import app
from app.core.database import db, row, rows
from app.core.decorators import admin_required, login_required
from app.core.modules import DOCUMENT_TYPES, MODULES
from app.core.permissions import admin, allowed
from app.core.security import audit, field
from app.core.ui import page
from app.core.utils import stamp
from app.services.approval_service import (
    WORKFLOW_MODULES,
    approval_chain,
    approval_stage,
    is_reviewer,
    next_reviewer,
    routed_record,
    workflow_hr_final,
)
from app.services.document_service import required_documents

# Note: Stacked patch routes sl_manage_approvers (L21650-L22152) and
# sl_wc_change (L29666-L29936) stay separate with their sl_*/sl_wc_* patch layers.
# Note: team_approvals is later wrapped via app.view_functions['team_approvals'] at L21637.


# --- ACTIVE REQUEST STATES (app.py L8821-L8827) ---
ACTIVE_REQUEST_STATES = (

    "Pending",
    "Open",
    "In Progress"

)


# --- MY WORKFLOW REQUESTS (app.py L10542-L10711) ---
@app.get("/my-requests")
@login_required
def my_workflow_requests():

    uid = g.user["id"]

    results = []

    for module in WORKFLOW_MODULES:

        if not allowed(module):

            continue

        config = MODULES[module]

        table = config["table"]

        sql = f"""

            SELECT *

            FROM {table}

            WHERE user_id=?

        """

        arguments = [uid]

        if table == "employee_records":

            sql += " AND module=?"

            arguments.append(module)

        sql += " ORDER BY id DESC"

        for item in rows(sql, arguments):

            results.append({

                "module": module,

                "id": item["id"],

                "type": config["title"],

                "status": item["status"],

                "created": item["created_at"],

                "stage": (

                    approval_stage(uid,module,item["id"])

                    if item["status"] in ACTIVE_REQUEST_STATES

                    else "Decision recorded"

                )

            })

    results.sort(

        key=lambda item: item["created"] or "",

        reverse=True

    )

    return page("My Requests", """

    <h1>My Requests</h1>

    <p class="muted">

        Track your submitted requests and approval progress.

    </p>

    <div class="card">

        <div class="toolbar">

            <h2>Request History</h2>

            {{ search() }}

        </div>

        <div class="table-wrap">

            <table class="workflow-table">

                <thead>

                    <tr>

                        <th>Reference</th>

                        <th>Request Type</th>

                        <th>Submitted</th>

                        <th>Status</th>

                        <th>Approval Stage</th>

                        <th>Details</th>

                    </tr>

                </thead>

                <tbody>

                    {% for item in results %}

                        <tr>

                            <td>#{{ item.id }}</td>

                            <td>{{ item.type }}</td>

                            <td>{{ item.created }}</td>

                            <td>{{ badge(item.status) }}</td>

                            <td>{{ item.stage }}</td>

                            <td>

                                <a
                                    class="btn btn-small btn-light"
                                    href="{{ url_for('module_page',module=item.module) }}"
                                >

                                    View Records

                                </a>

                            </td>

                        </tr>

                    {% else %}

                        <tr>

                            <td colspan="6">

                                You have not submitted any requests.

                            </td>

                        </tr>

                    {% endfor %}

                </tbody>

            </table>

        </div>

    </div>

    """, results=results)


# --- WORKFLOW SETTINGS (app.py L10718-L11581) ---
@app.route(
    "/workflow-settings",
    methods=["GET", "POST"]
)
@admin_required
def workflow_settings():

    uid = request.values.get(
        "uid",
        type=int
    )

    employees = rows("""

        SELECT id,name,employee_code

        FROM users

        WHERE role='Employee'

        ORDER BY name

    """)

    employee = None

    if uid:

        employee = row("""

            SELECT *

            FROM users

            WHERE id=?

            AND role='Employee'

        """, (uid,))

        if not employee:

            abort(404)

    candidates = rows("""

        SELECT id,name,designation,department

        FROM users

        WHERE role='Employee'

        AND status='Approved'

        AND id!=?

        ORDER BY name

    """, (uid or 0,))

    if request.method == "POST":

        if not employee:

            abort(400)

        required = [

            category

            for category in DOCUMENT_TYPES

            if category in request.form.getlist(
                "required_documents"
            )

        ]

        valid_ids = {

            candidate["id"]

            for candidate in candidates

        }

        allow_optional = (
            request.form.get("sl_allow_optional") == "1"
        )

        configurations = []

        for module in WORKFLOW_MODULES:

            lead_id = request.form.get(

                module + "_lead",

                type=int

            ) or None

            manager_id = request.form.get(

                module + "_manager",

                type=int

            ) or None

            if lead_id and lead_id not in valid_ids:

                abort(400)

            if manager_id and manager_id not in valid_ids:

                abort(400)

            if lead_id and lead_id == manager_id:

                abort(400)

            if not allow_optional:

                if not lead_id or not manager_id:

                    flash(
                        "Both Team Lead and Reporting Manager "
                        "are required for "
                        + MODULES[module]["title"],
                        "error"
                    )

                    return redirect(
                        url_for(
                            "workflow_settings",
                            uid=uid
                        )
                    )

            configurations.append((

                module,

                lead_id,

                manager_id

            ))

        connection = db()

        connection.execute("BEGIN IMMEDIATE")

        try:

            requirements_changed = (

                set(required)

                != set(required_documents(employee))

            )

            connection.execute("""

                UPDATE users

                SET project=?,

                    required_docs=?,

                    onboarded_at=CASE

                        WHEN ? THEN NULL

                        ELSE onboarded_at

                    END

                WHERE id=?

            """, (

                field("project", 200),

                "|".join(required),

                int(requirements_changed),

                uid

            ))

            for module, lead_id, manager_id in configurations:

                new_chain = [

                    reviewer

                    for reviewer in (lead_id,manager_id)

                    if reviewer

                ]

                old_chain = approval_chain(uid,module)

                old_hr_final = workflow_hr_final(uid, module)

                new_hr_final = (
                    request.form.get(module + "_hr_final") == "1"
                )

                # If HR changes a hierarchy, outstanding
                # requests must follow the new hierarchy.

                if (
                    old_chain != new_chain
                    or old_hr_final != new_hr_final
                ):

                    table = MODULES[module]["table"]

                    sql = f"""

                        SELECT id

                        FROM {table}

                        WHERE user_id=?

                        AND status IN (

                            'Pending',

                            'Open',

                            'In Progress'

                        )

                    """

                    arguments = [uid]

                    if table == "employee_records":

                        sql += " AND module=?"

                        arguments.append(module)

                    connection.execute(

                        "DELETE FROM delegated_approvals "

                        "WHERE module=? "

                        "AND record_id IN (" + sql + ")",

                        [module] + arguments

                    )

                connection.execute("""

                    INSERT INTO approval_routes

                    (

                        user_id,

                        module,

                        lead_id,

                        manager_id

                    )

                    VALUES (?,?,?,?)

                    ON CONFLICT(user_id,module)

                    DO UPDATE SET

                        lead_id=excluded.lead_id,

                        manager_id=excluded.manager_id

                """, (

                    uid,

                    module,

                    lead_id,

                    manager_id

                ))

            for workflow_module in WORKFLOW_MODULES:

                require_hr = int(
                    request.form.get(
                        workflow_module + "_hr_final"
                    ) == "1"
                )

                connection.execute("""

                    UPDATE approval_routes

                    SET hr_final=?

                    WHERE user_id=?
                    AND module=?

                """, (

                    require_hr,

                    uid,

                    workflow_module

                ))

            connection.execute("""

                INSERT INTO sl_approval_policy

                (user_id, allow_optional)

                VALUES (?,?)

                ON CONFLICT(user_id)

                DO UPDATE SET
                    allow_optional=excluded.allow_optional

            """, (

                uid,

                int(allow_optional)

            ))

            connection.commit()

        except Exception:

            connection.rollback()

            raise

        audit(

            f"Updated workflow configuration "
            f"for employee #{uid}"

        )

        flash("Employee configuration saved.")

        return redirect(

            url_for("workflow_settings",uid=uid)

        )

    routes = {}

    if employee:

        routes = {

            item["module"]: dict(item)

            for item in rows("""

                SELECT *

                FROM approval_routes

                WHERE user_id=?

            """, (uid,))

        }

    return page("Workflow Configuration", """

    <h1>Employee Workflow Configuration</h1>

    <p class="muted">

        Configure employee projects, mandatory documents
        and individual approval hierarchies.

    </p>

    <div class="card">

        <h2>Select Employee</h2>

        <form method="get">

            <select
                name="uid"
                onchange="this.form.submit()"
            >

                <option value="">

                    Select an Employee

                </option>

                {% for e in employees %}

                    <option
                        value="{{ e.id }}"
                        {{ 'selected' if uid==e.id else '' }}
                    >

                        {{ e.name }}

                        — {{ e.employee_code }}

                    </option>

                {% endfor %}

            </select>

        </form>

    </div>

    {% if employee %}

        <div class="card">

            <div class="workflow-request-header">

                <div>

                    <h2>{{ employee.name }}</h2>

                    <p>{{ employee.designation }}</p>

                    <p class="muted">

                        {{ employee.department }}

                    </p>

                </div>

                {% if employee.onboarded_at %}

                    {{ badge('Completed') }}

                {% else %}

                    {{ badge('Pending') }}

                {% endif %}

            </div>

            <div class="inline">

                <a
                    class="btn btn-light"
                    href="{{ url_for('employee_edit',user_id=uid) }}"
                >

                    Edit Employee Details

                </a>

                <a
                    class="btn btn-light"
                    href="{{ url_for('permissions',employee=uid) }}"
                >

                    Configure Permissions

                </a>

            </div>

        </div>

        <form method="post">

            {{ token() }}

            <input
                type="hidden"
                name="uid"
                value="{{ uid }}"
            >

            <div class="card">

                <h2>Employment Configuration</h2>

                <label>Assigned Project</label>

                <input
                    name="project"
                    value="{{ employee.project or '' }}"
                    placeholder="Enter project or site name"
                    maxlength="200"
                >

            </div>

            <div class="card">

                <h2>Mandatory Employee Documents</h2>

                <p class="muted">

                    Select the documents this employee
                    must provide with expiry dates.

                </p>

                {% for document in document_types %}

                    <label class="workflow-checkbox">

                        <input
                            type="checkbox"
                            name="required_documents"
                            value="{{ document }}"
                            {{ 'checked' if document in required else '' }}
                        >

                        {{ document }}

                    </label>

                {% endfor %}

            </div>

            <div class="card">

                

<div class="sl-approval-policy">

    <h2>Employee Approval Policy</h2>

    <label class="sl-policy-checkbox">

        <input

            type="checkbox"

            name="sl_allow_optional"

            id="sl-allow-optional"

            value="1"

            {% if sl_optional_stages(uid) %}

                checked

            {% endif %}

        >

        Regular employee — allow optional approval stages

    </label>

    <p class="muted">

        Enable this only for regular employees who are
        allowed to skip the Team Lead or Reporting
        Manager stage.

        Otherwise both stages are mandatory.

    </p>

</div>

<h2>Approval Hierarchy</h2>



                <div class="workflow-note">

                    Employee → Assigned Reviewer → Optional HR Approval.

                    Only employees with an HR-authorized exception may skip an approval stage.
                    If both fields are empty, requests go
                    directly to HR.

                </div>

                {% for module,title in workflow_modules %}

                    <div class="workflow-document">

                        <h2>{{ title }}</h2>

                        <div class="form-grid">

                            {% for role in ['lead','manager'] %}

                                <div>

                                    <label>

                                        {{ 'Team Lead'
                                           if role=='lead'
                                           else 'Reporting Manager' }}

                                    </label>

                                    <select
                                        name="{{ module }}_{{ role }}"

        data-sl-approval-stage="1"

        {% if not sl_optional_stages(uid) %}

            required

        {% endif %}
                                    >

                                        <option value="">

                                            {% if sl_optional_stages(uid) %}

            Skip This Approval Stage

        {% elif role == 'lead' %}

            Select Team Lead

        {% else %}

            Select Reporting Manager

        {% endif %}

                                        </option>

                                        {% for reviewer in candidates %}

                                            <option

                                                value="{{ reviewer.id }}"

                                                {{ 'selected'
                                                if routes.get(module,{}).get(role+'_id')==reviewer.id
                                                else '' }}

                                            >

                                                {{ reviewer.name }}

                                                — {{ reviewer.designation }}

                                                — {{ reviewer.department }}

                                            </option>

                                        {% endfor %}

                                    </select>

                                </div>

                            {% endfor %}

                        </div>

                    </div>

                {% endfor %}

                

    <div class="card">

        <h2>Final Approval Requirements</h2>

        <p class="muted">

            Decide whether each request requires HR approval
            after the assigned team lead or line manager
            has approved it.

        </p>

        <div class="table-wrap">

            <table class="workflow-table">

                <thead>

                    <tr>

                        <th>Request Type</th>

                        <th>Require Final HR Approval</th>

                        <th>Approval Behaviour</th>

                    </tr>

                </thead>

                <tbody>

                    {% for module,title in workflow_modules %}

                        <tr>

                            <td>

                                <strong>{{ title }}</strong>

                            </td>

                            <td>

                                <label style="
                                    display:flex;
                                    align-items:center;
                                    gap:10px;
                                    margin:0;
                                ">

                                    <input

                                        type="checkbox"

                                        name="{{ module }}_hr_final"

                                        value="1"

                                        style="
                                            width:18px;
                                            height:18px;
                                        "

                                        {% if routes.get(module,{}).get('hr_final',0) %}

                                            checked

                                        {% endif %}

                                    >

                                    Require HR

                                </label>

                            </td>

                            <td>

                                <small class="muted">

                                    Unchecked: The last assigned
                                    manager or team lead gives
                                    final approval.

                                </small>

                            </td>

                        </tr>

                    {% endfor %}

                </tbody>

            </table>

        </div>

        <div class="workflow-note">

            If no manager or team lead is assigned,
            the request goes directly to HR.

            HR retains administrator override access
            for every request.

        </div>

    </div>

    
<button class="btn btn-purple btn-block">

                    Save Employee Configuration

                </button>

            </div>

        </form>

    {% else %}

        <div class="card empty">

            Select an employee to configure their workspace
            and approval hierarchy.

        </div>

    {% endif %}

    """,

        uid=uid,

        employees=employees,

        employee=employee,

        candidates=candidates,

        routes=routes,

        document_types=DOCUMENT_TYPES,

        required=(

            required_documents(employee)

            if employee

            else []

        ),

        workflow_modules=[

            (module,MODULES[module]["title"])

            for module in WORKFLOW_MODULES

        ]

    )


# --- TEAM APPROVALS (app.py L11588-L11955) ---
@app.get("/team-approvals")
@login_required
def team_approvals():

    if not is_reviewer():

        abort(403)

    inbox = []

    for module in WORKFLOW_MODULES:

        config = MODULES[module]

        table = config["table"]

        sql = f"""

            SELECT r.*,u.name AS employee_name

            FROM {table} r

            JOIN users u ON u.id=r.user_id

            WHERE r.status IN (

                'Pending',

                'Open',

                'In Progress'

            )

        """

        arguments = []

        if table == "employee_records":

            sql += " AND r.module=?"

            arguments.append(module)

        if not admin():

            sql += """

                AND EXISTS (

                    SELECT 1

                    FROM approval_routes a

                    WHERE a.user_id=r.user_id

                    AND a.module=?

                    AND (

                        a.lead_id=?

                        OR a.manager_id=?

                    )

                )

            """

            arguments.extend([

                module,

                g.user["id"],

                g.user["id"]

            ])

        for item in rows(sql,arguments):

            reviewer_id = next_reviewer(

                item["user_id"],

                module,

                item["id"]

            )

            # Managers and team leads see only requests
            # currently assigned to them.

            if not admin():

                if reviewer_id != g.user["id"]:

                    continue

            inbox.append({

                "module": module,

                "id": item["id"],

                "employee": item["employee_name"],

                "title": config["title"],

                "status": item["status"],

                "stage": approval_stage(

                    item["user_id"],

                    module,

                    item["id"]

                ),

                "ready_for_hr": reviewer_id is None,

                "details": [

                    (

                        f["label"],

                        item[f["name"]]

                    )

                    for f in config["fields"]

                ]

            })

    return page("Approval Inbox", """

    <div class="page-heading">

        <div>

            <h1>Approval Inbox</h1>

            <p class="muted">

                Review and approve employee requests.

            </p>

        </div>

        {% if admin() %}

            <a
                class="btn btn-purple"
                href="{{ url_for('workflow_settings') }}"
            >

                Configure Approval Hierarchy

            </a>

        {% endif %}

    </div>

    <div class="stat-grid">

        <div class="stat">

            Pending Requests

            <div class="stat-number">

                {{ inbox|length }}

            </div>

        </div>

        <div class="stat">

            Approval Workspace

            <div style="font-size:19px;margin-top:12px">

                {{ 'HR Administration'
                   if admin()
                   else 'Assigned Reviewer' }}

            </div>

        </div>

    </div>

    {% for item in inbox %}

        <div class="workflow-request">

            <div class="workflow-request-header">

                <div>

                    <h2>{{ item.title }}</h2>

                    <strong>{{ item.employee }}</strong>

                    <p class="muted">

                        Request #{{ item.id }}

                    </p>

                </div>

                <span class="workflow-waiting">

                    {{ item.stage }}

                </span>

            </div>

            <div class="employee-details-grid">

                {% for label,value in item.details %}

                    <div class="employee-detail">

                        <span>{{ label }}</span>

                        <strong>{{ value or '—' }}</strong>

                    </div>

                {% endfor %}

            </div>

            <br>

            {% if admin() %}

                {% if item.ready_for_hr %}

                    <a
                        class="btn btn-purple"
                        href="{{ url_for(
                            'review_record',
                            module=item.module,
                            record_id=item.id
                        ) }}"
                    >

                        HR Final Review

                    </a>

                {% else %}

                    <p class="muted">

                        The assigned reviewer must
                        complete their approval first.

                    </p>

                {% endif %}

            {% else %}

                <form
                    method="post"
                    action="{{ url_for(
                        'delegated_decision',
                        module=item.module,
                        record_id=item.id
                    ) }}"
                >

                    {{ token() }}

                    <label>Approval Remarks</label>

                    <textarea
                        name="remarks"
                        maxlength="1000"
                        placeholder="Enter comments or reason for rejection"
                    ></textarea>

                    <br><br>

                    <div class="inline">

                        <button
                            class="btn"
                            name="decision"
                            value="Approved"
                        >

                            Approve and Forward

                        </button>

                        <button
                            class="btn btn-red"
                            name="decision"
                            value="Rejected"
                        >

                            Reject Request

                        </button>

                    </div>

                </form>

            {% endif %}

        </div>

    {% else %}

        <div class="card empty">

            <h2>No Pending Requests</h2>

            There are currently no requests assigned to you.

        </div>

    {% endfor %}

    {% if admin() %}

        <div class="card">

            <h2>Other HR Approvals</h2>

            <p>

                Review employee registrations, documents
                and other company records.

            </p>

            <a
                class="btn"
                href="{{ url_for('approvals') }}"
            >

                Open Central HR Approvals

            </a>

        </div>

    {% endif %}

    """, inbox=inbox)


# --- DELEGATED DECISION (app.py L11962-L12209) ---
@app.post(
    "/team-approvals/<module>/<int:record_id>"
)
@login_required
def delegated_decision(module, record_id):

    # HR final approval is handled by the original HR route.

    if admin():

        abort(403)

    result = field("decision")

    remarks = field("remarks",1000)

    final_approval = False

    if result not in ("Approved","Rejected"):

        abort(400)

    if result == "Rejected" and not remarks:

        flash(

            "Please enter the reason for rejection.",

            "error"

        )

        return redirect(url_for("team_approvals"))

    connection = db()

    connection.execute("BEGIN IMMEDIATE")

    try:

        record = routed_record(module,record_id)

        if record["status"] not in ACTIVE_REQUEST_STATES:

            abort(409)

        reviewer_id = next_reviewer(

            record["user_id"],

            module,

            record_id

        )

        if reviewer_id != g.user["id"]:

            abort(403)

        if result == "Approved":

            connection.execute("""

                INSERT INTO delegated_approvals

                (

                    module,

                    record_id,

                    reviewer_id,

                    decided_at

                )

                VALUES (?,?,?,?)

            """, (

                module,

                record_id,

                g.user["id"],

                stamp()

            ))

            remaining_reviewer = next_reviewer(

                record["user_id"],

                module,

                record_id

            )

            require_hr = workflow_hr_final(

                record["user_id"],

                module

            )

            # The last assigned reviewer becomes
            # the final approver when HR is not required.

            if remaining_reviewer is None and not require_hr:

                table = MODULES[module]["table"]

                sql = (

                    f"UPDATE {table} "

                    "SET status=? "

                    "WHERE id=?"

                )

                parameters = [

                    "Approved",

                    record_id

                ]

                if table == "employee_records":

                    sql += " AND module=?"

                    parameters.append(module)

                connection.execute(

                    sql,

                    parameters

                )

                final_approval = True

        else:

            table = MODULES[module]["table"]

            connection.execute(

                f"UPDATE {table} "

                "SET status='Rejected' "

                "WHERE id=?",

                (record_id,)

            )

        # STORE APPROVAL HISTORY

        connection.execute("""

            INSERT INTO approval_history

            (

                module,

                record_id,

                employee_id,

                decision,

                decided_by,

                remarks,

                created_at

            )

            VALUES (?,?,?,?,?,?,?)

        """, (

            module,

            record_id,

            record["user_id"],

            ("Approved" if final_approval else "Delegated " + result),

            g.user["id"],

            remarks,

            stamp()

        ))

        connection.commit()

    except Exception:

        connection.rollback()

        raise

    audit(

        f"{result} {module} request #{record_id} "

        "as assigned reviewer"

    )

    if result == "Approved":

        flash(

            (
                "Request fully approved. No further HR approval is required."
                if final_approval
                else "Request approved and forwarded to the next approval stage."
            )

        )

    else:

        flash("Request rejected.")

    return redirect(

        url_for("team_approvals")

    )
