import os
import re
import sqlite3
import uuid
from datetime import date
from pathlib import Path

from flask import abort, flash, g, redirect, request, send_from_directory, url_for
from werkzeug.utils import secure_filename

from config import ALLOWED_FILES, UPLOADS
from app import app
from app.core.database import db, row, save
from app.core.decorators import admin_required, login_required
from app.core.modules import MODULES
from app.core.permissions import admin, require
from app.core.security import audit, field
from app.core.ui import page
from app.core.utils import stamp, today
from app.models.employee_record import get_module, module_rows, owned_record, validate_record
from app.models.user import selected_employee, staff_list
from app.repositories.attendance_repository import current_attendance
from app.routes.dashboard import ATTENDANCE_CARD
from app.services.approval_service import WORKFLOW_MODULES, decision, sl_insert_request
from app.services.employee_service import validate_fields


def ensure_document_uploader_column():
    """Safely migrate older document tables before reading/writing uploader."""
    columns = {
        item[1] for item in db().execute("PRAGMA table_info(documents)")
    }
    if "uploaded_by" not in columns:
        db().execute(
            "ALTER TABLE documents ADD COLUMN uploaded_by INTEGER "
            "REFERENCES users(id)"
        )
        db().commit()
    if "rejection_comment" not in columns:
        db().execute(
            "ALTER TABLE documents ADD COLUMN rejection_comment TEXT"
        )
        db().commit()


# --- GENERIC MODULE LIST & CREATE (app.py L5877-L6038) ---
@app.route("/module/<module>", methods=["GET", "POST"])
@login_required
def module_page(module):

    config = get_module(module)

    require(module)

    if module == "documents":
        ensure_document_uploader_column()

    table = config["table"]

    if request.method == "POST":

        require(module, "create")

        if module == "attendance":
            abort(403)

        data = validate_fields(config["fields"])

        validate_record(module, data)

        uid = selected_employee()

        data["user_id"] = uid

        if module != "attendance":
            data["status"] = config["initial"]

        if table == "employee_records":

            data.update({
                "module": module,
                "created_by": g.user["id"],
                "created_at": stamp()
            })

            if admin() and module not in WORKFLOW_MODULES:
                data["status"] = "Approved"

        elif table == "tasks":

            data["created_by"] = g.user["id"]
            data["created_at"] = stamp()

        elif table == "documents":

            uploaded = request.files.get("document")

            if not uploaded or not uploaded.filename:
                abort(400)

            original = secure_filename(uploaded.filename)

            extension = (
                original.rsplit(".", 1)[-1].lower()
                if "." in original else ""
            )

            if extension not in ALLOWED_FILES:

                flash("Unsupported file type.", "error")

                return redirect(
                    url_for("module_page", module=module)
                )

            filename = uuid.uuid4().hex + "." + extension

            uploaded.save(UPLOADS / filename)

            data.update({
                "filename": filename,
                "original_name": original,
                "uploaded_at": stamp(),
                "uploaded_by": g.user["id"]
            })

        elif table == "attendance":

            data["check_out"] = data.get("check_out") or None

        else:

            data["created_at"] = stamp()

        try:

            record_id = sl_insert_request(module, table, data)

        except Exception as error:

            db().rollback()

            if module == "documents":

                (UPLOADS / data["filename"]).unlink(
                    missing_ok=True
                )

            if isinstance(error, sqlite3.IntegrityError):

                flash(
                    "Record conflicts with existing data.",
                    "error"
                )

                return redirect(
                    url_for("module_page", module=module)
                )

            raise

        audit(f"Created {module} record #{record_id}")

        if table == "employee_records" and admin() and module not in WORKFLOW_MODULES:

            decision(
                module, record_id, uid, "Approved"
            )

        flash("Record saved successfully.")

        return redirect(url_for("module_page", module=module))

    employee_filter = (
        request.args.get("employee", type=int)
        if admin() else None
    )

    records = module_rows(module, employee_filter)

    status_filter = request.args.get("status")

    if status_filter and module != "attendance":

        records = [
            item for item in records
            if item["status"] == status_filter
        ]

    document_expiry_status = {}
    if module == "documents":
        today_date = date.fromisoformat(today())
        for item in records:
            raw_expiry = item["expiry_date"]
            try:
                expiry_date = date.fromisoformat(str(raw_expiry)[:10])
                days_remaining = (expiry_date - today_date).days
                document_expiry_status[item["id"]] = (
                    "Expired" if days_remaining < 0
                    else "Expiring Soon" if days_remaining <= 30
                    else "Active"
                )
            except (TypeError, ValueError):
                document_expiry_status[item["id"]] = "Unknown"

    attendance_html = (
        ATTENDANCE_CARD if module == "attendance" else ""
    )

    return page(config["title"], """

    <div class="page-heading">

    <div>
    <h1>{{ title }}</h1>
    <p class="muted">Manage and review authorized records.</p>
    </div>

    </div>

    {% if module == 'documents' %}
    <style>
      .documents-record-table{width:100%;min-width:1050px;table-layout:fixed;border-collapse:separate;border-spacing:0}
      .documents-record-table .doc-validity{display:inline-flex;align-items:center;padding:5px 9px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap}
      .documents-record-table .doc-validity.active{background:#e7f5ec;color:#176b35}
      .documents-record-table .doc-validity.expired{background:#fde9e8;color:#a5221b}
      .documents-record-table .doc-validity.expiring-soon{background:#fff1dc;color:#965800}
      .documents-record-table .doc-validity.unknown{background:#f0f0f0;color:#555}
      .documents-record-table .document-detail-link{font-weight:650;color:#111;text-decoration:none}
      .documents-record-table .document-detail-link:hover{color:#493669;text-decoration:underline}
      .documents-record-table th,.documents-record-table td{height:1px!important;min-height:0!important;padding:11px 12px!important;line-height:1.4!important;vertical-align:middle!important;text-align:left!important;white-space:normal}
      .documents-record-table th{white-space:nowrap;font-size:11px;letter-spacing:.045em}
      .documents-record-table td:last-child,.documents-record-table th:last-child{text-align:center!important}
      .documents-record-table td:nth-last-child(2),.documents-record-table th:nth-last-child(2){text-align:left!important}
      .documents-record-table tbody tr{height:auto!important;min-height:0!important}
      .documents-record-table td.prewrap{white-space:normal!important;overflow-wrap:anywhere}
      .documents-record-table td:last-child .inline{display:flex!important;align-items:center!important;justify-content:flex-start!important;flex-wrap:nowrap!important;gap:7px!important}
      .documents-record-table td:last-child form{display:inline-flex!important;margin:0!important}
      .documents-record-table .document-icon-btn{width:36px;height:36px;min-width:36px;display:inline-flex;align-items:center;justify-content:center;padding:0!important;border:1px solid #d7d7d7;border-radius:7px;background:#fff;color:#252525;text-decoration:none;cursor:pointer;box-shadow:none}
      .documents-record-table .document-icon-btn:hover{background:#f2f2f2;border-color:#999}
      .documents-record-table .document-icon-btn svg{width:17px;height:17px;display:block;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
      .documents-record-table .document-icon-btn.review{background:#111;color:#fff;border-color:#111}
      .documents-record-table .document-icon-btn.delete{border-style:dashed;color:#555}
      .documents-record-table tbody tr:hover{background:#fafafa}
    </style>
    {% endif %}

    """ + attendance_html + '\n\n    {% if allowed(module,\'create\') and module!=\'attendance\' %}\n\n    <details class="card"\n    {{ \'open\' if request.args.get(\'new\')==\'1\' else \'\' }}>\n\n    <summary style="cursor:pointer;font-weight:700">\n    + Add New Record\n    </summary>\n\n    <br>\n\n    <form method="post" enctype="multipart/form-data">\n\n    {{ token() }}\n\n    <div class="form-grid">\n\n    {{ employee_picker(staff,employee_filter) }}\n\n    {% for f in config.fields %}\n\n    {{ input_field(f,today if f.name==\'record_date\' else \'\') }}\n\n    {% endfor %}\n\n    {% if module==\'documents\' %}\n\n    <div class="form-group">\n    <label>Upload Document</label>\n    <input type="file" name="document"\n    accept=".pdf,.png,.jpg,.jpeg,.docx,.xlsx" required>\n    </div>\n\n    {% endif %}\n\n    </div>\n\n    \n\n\n\n{% if module in sl_approval_modules %}\n\n{% set people = sl_all_approval_people() %}\n\n<div class="sl-team-approval">\n\n    <div class="sl-team-heading">\n\n        <div>\n            <h2>Choose Approvers</h2>\n            <p class="muted">\n                Select individual people or departments.\n            </p>\n        </div>\n\n        <span class="sl-team-count">0 selected</span>\n\n    </div>\n\n    <div class="sl-team-control">\n\n        <div class="sl-team-selected"></div>\n\n        <details class="sl-team-dropdown">\n\n            <summary>\n                Select People or Teams\n                <span>⌄</span>\n            </summary>\n\n            <div class="sl-team-panel">\n\n                <input\n                    type="search"\n                    class="sl-team-search"\n                    placeholder="Search name or department..."\n                    autocomplete="off"\n                >\n\n                <div class="sl-team-list">\n\n                    <h4>Teams / Departments</h4>\n\n                    {% for department in\n                        people|groupby(\'department\') %}\n\n                        <label\n                            class="sl-team-option"\n                            data-search="{{ department.grouper|lower }}"\n                        >\n\n                            <input\n                                type="checkbox"\n                                class="sl-department-checkbox"\n                                data-department="{{ department.grouper }}"\n                            >\n\n                            <div>\n                                <strong>\n                                    {{ department.grouper }}\n                                </strong>\n\n                                <small>\n                                    {{ department.list|length }}\n                                    available members\n                                </small>\n                            </div>\n\n                        </label>\n\n                    {% endfor %}\n\n                    <h4>Individual Employees</h4>\n\n                    {% for person in people %}\n\n                        <label\n                            class="sl-team-option"\n                            data-search="{{\n                                (\n                                    person.name ~ \' \' ~\n                                    person.department ~ \' \' ~\n                                    person.designation\n                                )|lower\n                            }}"\n                        >\n\n                            <input\n                                type="checkbox"\n                                name="sl_reviewer"\n                                value="{{ person.id }}"\n                                data-name="{{ person.name }}"\n                                data-department="{{ person.department }}"\n                            >\n\n                            <div>\n                                <strong>{{ person.name }}</strong>\n\n                                <small>\n                                    {{ person.designation }}\n                                    · {{ person.department }}\n                                </small>\n                            </div>\n\n                        </label>\n\n                    {% endfor %}\n\n                </div>\n\n                <div class="sl-team-footer">\n\n                    <button\n                        type="button"\n                        class="btn btn-light sl-team-clear"\n                    >\n                        Clear\n                    </button>\n\n                    <button\n                        type="button"\n                        class="btn btn-purple sl-team-done"\n                    >\n                        Done\n                    </button>\n\n                </div>\n\n            </div>\n\n        </details>\n\n    </div>\n\n    <label class="sl-include-hr">\n\n        <input\n            type="checkbox"\n            name="sl_request_hr"\n            value="1"\n        >\n\n        Include final HR approval\n\n    </label>\n\n    <p class="muted">\n        Mandatory reviewers are included automatically.\n        Every selected reviewer must approve.\n        HR approval is also required when configured by HR.\n    </p>\n\n</div>\n\n<script>\n\n(() => {\n\n    const sections = document.querySelectorAll(\n        ".sl-team-approval"\n    );\n\n    sections.forEach(root => {\n\n        if (root.dataset.ready) return;\n\n        root.dataset.ready = "1";\n\n        const dropdown = root.querySelector("details");\n\n        const people = Array.from(\n            root.querySelectorAll(\n                \'input[name="sl_reviewer"]\'\n            )\n        );\n\n        const departments = Array.from(\n            root.querySelectorAll(\n                ".sl-department-checkbox"\n            )\n        );\n\n        const selected = root.querySelector(\n            ".sl-team-selected"\n        );\n\n        const search = root.querySelector(\n            ".sl-team-search"\n        );\n\n        const form = root.closest("form");\n\n        const owner = form\n            ? form.querySelector(\'[name="user_id"]\')\n            : null;\n\n        function refresh() {\n\n            const checked = people.filter(\n                person => person.checked\n                && !person.disabled\n            );\n\n            selected.replaceChildren();\n\n            root.querySelector(\n                ".sl-team-count"\n            ).textContent = checked.length + " selected";\n\n            root.querySelector(\n                ".sl-team-done"\n            ).textContent = "Done (" + checked.length + ")";\n\n            if (!checked.length) {\n\n                const placeholder =\n                    document.createElement("span");\n\n                placeholder.textContent =\n                    "Use configured approval route";\n\n                placeholder.className = "muted";\n\n                selected.appendChild(placeholder);\n\n            }\n\n            checked.forEach(person => {\n\n                const chip =\n                    document.createElement("button");\n\n                chip.type = "button";\n\n                chip.className = "sl-team-chip";\n\n                chip.textContent =\n                    person.dataset.name + " ×";\n\n                chip.addEventListener("click", () => {\n\n                    person.checked = false;\n                    refresh();\n\n                });\n\n                selected.appendChild(chip);\n\n            });\n\n            departments.forEach(team => {\n\n                const members = people.filter(\n                    person =>\n                        person.dataset.department\n                        === team.dataset.department\n                        && !person.disabled\n                );\n\n                const total = members.filter(\n                    person => person.checked\n                ).length;\n\n                team.disabled = !members.length;\n\n                team.checked =\n                    members.length > 0\n                    && total === members.length;\n\n                team.indeterminate =\n                    total > 0\n                    && total < members.length;\n\n            });\n\n        }\n\n        function updateOwner() {\n\n            if (owner) {\n\n                people.forEach(person => {\n\n                    person.disabled =\n                        person.value === owner.value;\n\n                    if (person.disabled) {\n                        person.checked = false;\n                    }\n\n                });\n\n            }\n\n            refresh();\n\n        }\n\n        if (owner) {\n\n            owner.addEventListener(\n                "change",\n                updateOwner\n            );\n\n        }\n\n        people.forEach(person => {\n\n            person.addEventListener(\n                "change",\n                refresh\n            );\n\n        });\n\n        departments.forEach(team => {\n\n            team.addEventListener("change", () => {\n\n                people.forEach(person => {\n\n                    if (\n                        !person.disabled\n                        && person.dataset.department\n                        === team.dataset.department\n                    ) {\n\n                        person.checked = team.checked;\n\n                    }\n\n                });\n\n                refresh();\n\n            });\n\n        });\n\n        search.addEventListener("input", () => {\n\n            const query =\n                search.value.toLowerCase().trim();\n\n            root.querySelectorAll(\n                ".sl-team-option"\n            ).forEach(option => {\n\n                option.hidden =\n                    !option.dataset.search.includes(query);\n\n            });\n\n        });\n\n        root.querySelector(\n            ".sl-team-clear"\n        ).addEventListener("click", () => {\n\n            people.forEach(person => {\n\n                person.checked = false;\n\n            });\n\n            refresh();\n\n        });\n\n        root.querySelector(\n            ".sl-team-done"\n        ).addEventListener("click", () => {\n\n            dropdown.open = false;\n\n        });\n\n        document.addEventListener("click", event => {\n\n            if (!root.contains(event.target)) {\n\n                dropdown.open = false;\n\n            }\n\n        });\n\n        if (form) {\n\n            form.addEventListener("submit", event => {\n\n                const total = people.filter(\n                    person => person.checked\n                    && !person.disabled\n                ).length;\n\n                if (total > 50) {\n\n                    event.preventDefault();\n\n                    alert(\n                        "Select a maximum of 50 reviewers."\n                    );\n\n                }\n\n            });\n\n        }\n\n        updateOwner();\n\n    });\n\n})();\n\n</script>\n\n{% endif %}\n\n\n\n\n<button class="btn">Save Record</button>\n\n    </form>\n\n    </details>\n\n    {% endif %}\n\n    <div class="card">\n\n    <div class="toolbar">\n    <h2>{{ title }} Records</h2>\n    {{ search() }}\n    </div>\n\n    {% if admin() %}\n\n    <form method="get" class="inline">\n\n    <select name="employee" onchange="this.form.submit()">\n\n    <option value="">All Employees</option>\n\n    {% for employee in staff %}\n    <option value="{{ employee.id }}"\n    {{ \'selected\' if employee_filter==employee.id else \'\' }}>\n    {{ employee.name }}\n    </option>\n    {% endfor %}\n\n    </select>\n\n    {% if module!=\'attendance\' %}\n\n    <select name="status" onchange="this.form.submit()">\n\n    <option value="">All Statuses</option>\n\n    {% for status in config.statuses %}\n    <option {{ \'selected\' if request.args.get(\'status\')==status else \'\' }}>\n    {{ status }}\n    </option>\n    {% endfor %}\n\n    </select>\n\n    {% endif %}\n\n    </form>\n\n    <br><br>\n\n    {% endif %}\n\n    <div class="table-wrap">\n\n    <table class="{{ \'attendance-table\' if module == \'attendance\' else (\'documents-record-table\' if module == \'documents\' else \'\') }}">\n{% if module == \'documents\' %}<colgroup><col style="width:13%"><col style="width:10%"><col style="width:14%"><col style="width:14%"><col style="width:13%"><col style="width:10%"><col style="width:16%"><col style="width:10%"></colgroup>{% endif %}\n\n    <thead>\n\n    <tr>\n\n    <th>Employee</th>\n{% if module == \'documents\' %}<th>Document ID</th>{% endif %}\n\n{% if module != \'documents\' %}<th>Created (UAE)</th>{% endif %}\n\n{% if sl_wc_enabled(module) %}\n\n<th>Work Status</th>\n\n<th>Completed / Closed At</th>\n\n{% endif %}\n\n\n\n    {% for f in config.fields %}\n    <th>{{ f.label }}</th>\n    {% endfor %}\n\n    {% if module!=\'attendance\' %}\n    <th>Status</th>\n    {% endif %}\n\n    \n    <th>\n        {{ \'Status / Actions\'\n        if module == \'attendance\'\n        else \'Actions\' }}\n    </th>\n    {% if module == \'documents\' %}<th>Expiry Status</th>{% endif %}\n    \n\n    </tr>\n\n    </thead>\n\n    <tbody>\n\n    \n    {% set sl_wc_states = sl_wc_load(module, records) %}\n\n    {% for item in records %}\n    \n\n    <tr>\n\n    <td>{{ item.employee_name }}</td>\n{% if module == \'documents\' %}<td><span style="font-family:ui-monospace,monospace;font-size:12px;font-weight:650">DOC-{{ \'%06d\'|format(item.id) }}</span></td>{% endif %}\n\n{% if module != \'documents\' %}<td class="sl-wc-date">{{ sl_wc_created(module, item) }}</td>{% endif %}\n\n{% if sl_wc_enabled(module) %}\n\n{% set finished = sl_wc_states.get(item.id) %}\n\n<td>\n\n    <span class="sl-wc-status\n        {{ \'done\' if finished else \'active\' }}">\n\n        {% if finished %}\n\n            {{\n                \'Closed\'\n                if module in [\'tickets\',\'support\']\n                else \'Completed\'\n            }}\n\n        {% else %}\n\n            {{\n                \'Open\'\n                if module in [\'tickets\',\'support\']\n                else \'In Progress\'\n            }}\n\n        {% endif %}\n\n    </span>\n\n    {% if sl_wc_can_change(module, item) %}\n\n    <form\n        method="post"\n        class="sl-wc-form"\n        action="{{ url_for(\n            \'sl_wc_change\',\n            module=module,\n            record_id=item.id\n        ) }}"\n    >\n\n        {{ token() }}\n\n        <input\n            type="hidden"\n            name="action"\n            value="{{ \'reopen\' if finished else \'close\' }}"\n        >\n\n        <button\n            type="submit"\n            class="sl-wc-button\n            {{ \'reopen\' if finished else \'\' }}"\n        >\n\n            {{\n                \'Reopen\' if finished else\n                (\n                    \'Close\'\n                    if module in [\'tickets\',\'support\']\n                    else \'Complete\'\n                )\n            }}\n\n        </button>\n\n    </form>\n\n    {% endif %}\n\n</td>\n\n<td class="sl-wc-date">\n\n    {% if finished %}\n\n        {{ sl_wc_format(finished.closed_at) }}\n\n        <small>\n\n            By {{ finished.closed_by_name\n                or \'Former employee\' }}\n\n        </small>\n\n    {% else %}\n\n        —\n\n    {% endif %}\n\n</td>\n\n{% endif %}\n\n\n\n    {% for f in config.fields %}\n\n    <td class="prewrap">\n\n    {{ item[f.name] if item[f.name] is not none else \'—\' }}\n\n    {% if module == \'attendance\'\n    and f.name in [\'check_in\', \'check_out\'] %}\n\n        {% set direction =\n            \'in\' if f.name == \'check_in\' else \'out\'\n        %}\n\n        {% set has_photo =\n            item.has_in_photo\n            if direction == \'in\'\n            else item.has_out_photo\n        %}\n\n        {% if has_photo %}\n\n            {% set photo_url = url_for(\n                \'attendance_photo\',\n                record_id=item.id,\n                direction=direction\n            ) %}\n\n            <div style="margin-top:10px;">\n\n                <a href="{{ photo_url }}"\n                   target="_blank"\n                   rel="noopener">\n\n                    <img\n\n                        src="{{ photo_url }}"\n\n                        alt="{{ \'Check-in\'\n                        if direction == \'in\'\n                        else \'Check-out\' }} photo"\n\n                        loading="lazy"\n\n                        style="\n                            width:150px;\n                            max-width:100%;\n                            height:105px;\n                            object-fit:cover;\n                            border-radius:8px;\n                            display:block;\n                        "\n\n                    >\n\n                    <small>\n                        View full photo\n                    </small>\n\n                </a>\n\n            </div>\n\n        {% elif item[f.name] %}\n\n            <div class="muted">\n\n                No photo recorded\n\n            </div>\n\n        {% else %}\n\n            <div class="muted">\n\n                Pending\n\n            </div>\n\n        {% endif %}\n\n    {% endif %}\n\n\n\n    {% if f.name==\'expiry_date\' and item[f.name] and item[f.name]<today %}\n    <div class="red">Expired</div>\n    {% endif %}\n\n    </td>\n\n    {% endfor %}\n\n    {% if module!=\'attendance\' %}\n    \n\n        <td>\n\n            {{ badge(item.status) }}\n\n            {% if module in workflow_modules\n                and item.status in active_request_states %}\n\n                <small style="\n                    display:block;\n                    margin-top:6px;\n                    white-space:normal;\n                    color:#555555;\n                ">\n\n                    {{ approval_stage(\n                        item.user_id,\n                        module,\n                        item.id\n                    ) }}\n\n                </small>\n\n            {% endif %}\n\n        </td>\n\n        \n    {% endif %}\n\n    <td>\n\n    <div class="inline">\n\n    \n\n    {% if module == \'attendance\' %}\n\n        {% if item.check_out %}\n\n            {{ badge(\'Completed\') }}\n\n        {% else %}\n\n            {{ badge(\'In Progress\') }}\n\n        {% endif %}\n\n    {% endif %}\n\n    {% if module == "documents" %}\n<a class="document-icon-btn" title="View document details" aria-label="View document details" href="{{ url_for(\'document_detail\', record_id=item.id) }}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg></a>\n<a class="document-icon-btn" title="Download document" aria-label="Download document" href="{{ url_for(\'download_document\', record_id=item.id) }}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M5 20h14"/></svg></a>\n{% endif %}\n{% if can_modify(module, item, "edit") %}\n{% if module == "documents" %}<a class="document-icon-btn" title="Edit document" aria-label="Edit document" href="{{ url_for(\'edit_record\', module=module, record_id=item.id) }}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/></svg></a>{% else %}<a class="btn btn-small btn-light" href="{{ url_for(\'edit_record\', module=module, record_id=item.id) }}">Edit</a>{% endif %}\n{% endif %}\n{% if module != "documents" and can_modify(module, item, "delete") %}\n<form method="post" action="{{ url_for(\'delete_record\', module=module, record_id=item.id) }}" onsubmit="return confirm(\'Delete this record?\')">\n{{ token() }}\n{% if module == "documents" %}<button type="submit" class="document-icon-btn delete" title="Delete document" aria-label="Delete document"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2m3 0-1 14H6L5 6m4 4v6m6-6v6"/></svg></button>{% else %}<button class="btn btn-small btn-red">Delete</button>{% endif %}\n</form>\n{% endif %}\n{% if admin() and module != "attendance" and module != "documents" %}\n<a class="btn btn-small btn-purple" href="{{ url_for(\'review_record\', module=module, record_id=item.id) }}">Review</a>\n{% endif %}\n\n    {% if module==\'tasks\' and not admin()\n    and allowed(\'tasks\',\'edit\')\n    and item.status in [\'Pending\',\'In Progress\'] %}\n\n    <form method="post"\n    action="{{ url_for(\'complete_task\',record_id=item.id) }}">\n    {{ token() }}\n    <button class="btn btn-small">Complete</button>\n    </form>\n\n    {% endif %}\n\n    </div>\n\n    </td>\n    {% if module == \'documents\' %}\n    {% set validity = document_expiry_status.get(item.id, \'Unknown\') %}\n    <td><span class="doc-validity {{ validity|lower|replace(\' \', \'-\') }}">{{ validity }}</span></td>\n    {% endif %}\n\n    </tr>\n\n    {% if module in [\'tickets\',\'support\'] and item.reply %}\n\n    <tr>\n    <td colspan="{{ (config.fields|length+3) + 1 + (2 if sl_wc_enabled(module) else 0) }}">\n    <strong>HR Response:</strong>\n    <p class="prewrap">{{ item.reply }}</p>\n    {% if module==\'tickets\' %}\n    <p class="muted">Assigned to: {{ item.assigned_to or \'—\' }}</p>\n    {% endif %}\n    </td>\n    </tr>\n\n    {% endif %}\n\n    {% else %}\n\n    <tr>\n    <td colspan="{{ (config.fields|length+3) + 1 + (2 if sl_wc_enabled(module) else 0) }}" class="empty">\n    No records available.\n    </td>\n    </tr>\n\n    {% endfor %}\n\n    </tbody>\n    </table>\n    </div>\n    </div>\n\n    ',
        module=module,
        config=config,
        records=records,
        staff=staff_list() if admin() else [],
        employee_filter=employee_filter,
        current=current_attendance(),
        document_expiry_status=document_expiry_status
    )


@app.route("/documents/<int:record_id>", methods=["GET", "POST"])
@login_required
def document_detail(record_id):
    """Document detail, review, expiry notification, and file access."""
    ensure_document_uploader_column()
    document = owned_record("documents", record_id, "view")
    employee = row(
        "SELECT name,employee_code FROM users WHERE id=?",
        (document["user_id"],)
    )
    uploader_id = document["uploaded_by"] or document["user_id"]
    uploader = row("SELECT name FROM users WHERE id=?", (uploader_id,))

    if request.method == "POST":
        if not admin():
            abort(403)

        action = request.form.get("action", "")
        if action in {"approve", "reject"}:
            status = "Verified" if action == "approve" else "Rejected"
            rejection_comment = (request.form.get("rejection_comment") or "").strip()[:2000] if action == "reject" else ""
            save("UPDATE documents SET status=?, rejection_comment=? WHERE id=?", (status, rejection_comment or None, record_id))
            decision("documents", record_id, document["user_id"], status)
            audit(f"HR {action}d document #{record_id}")
            flash("Document decision saved.")
        elif action == "notify_expired":
            try:
                expiry = date.fromisoformat(str(document["expiry_date"])[:10])
            except (TypeError, ValueError):
                abort(400)
            if expiry >= date.fromisoformat(today()):
                flash("This document has not expired yet.", "error")
            else:
                message = (
                    f"Your {document['category'] or 'document'} "
                    f"({document['title'] or document['original_name']}) "
                    f"expired on {expiry.isoformat()}. Please upload an updated copy."
                )
                save("""
                    INSERT INTO sl_notifications
                    (user_id,module,record_id,kind,message,created_at)
                    VALUES (?, 'documents', ?, 'document_expiry', ?, ?)
                """, (document["user_id"], record_id, message, stamp()))
                audit(f"Notified employee #{document['user_id']} about expired document #{record_id}")
                flash("Expiry notification sent to the employee.")
        else:
            abort(400)

        return redirect(url_for("document_detail", record_id=record_id))

    today_date = date.fromisoformat(today())
    try:
        expiry_date = date.fromisoformat(str(document["expiry_date"])[:10])
        days_left = (expiry_date - today_date).days
        expiry_state = "Expired" if days_left < 0 else "Expiring Soon" if days_left <= 30 else "Active"
    except (TypeError, ValueError):
        expiry_state = "Unknown"

    extension = (document["original_name"] or "").rsplit(".", 1)[-1].lower()
    preview_image = extension in {"jpg", "jpeg", "png"}
    preview_pdf = extension == "pdf"

    return page("Document Details", """
      <style>
        .doc-detail{max-width:980px;margin:0 auto}.doc-info-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.doc-info{padding:13px 15px;border:1px solid #e5e5e5;border-radius:8px;background:#fafafa}.doc-info strong,.doc-info span{display:block}.doc-info strong{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:#666;margin-bottom:5px}.doc-info span{font-size:14px;font-weight:550;overflow-wrap:anywhere}.doc-expiry{display:inline-flex;padding:5px 10px;border-radius:20px;font-size:12px;font-weight:700}.doc-expiry.active{background:#e7f5ec;color:#176b35}.doc-expiry.expired{background:#fde9e8;color:#a5221b}.doc-expiry.expiring-soon{background:#fff1dc;color:#965800}.doc-preview{width:100%;height:min(72vh,760px);border:1px solid #ddd;border-radius:8px;background:#f7f7f7}.doc-preview-image{display:block;max-width:100%;max-height:72vh;margin:auto;border-radius:8px}.doc-actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:18px}.doc-review-forms{display:flex;gap:9px;flex-wrap:wrap;margin-top:16px;padding-top:16px;border-top:1px solid #e5e5e5}@media(max-width:650px){.doc-info-grid{grid-template-columns:1fr}}
      </style>
      <main class="doc-detail">
        <div class="page-heading" style="display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap">
          <div><p class="muted" style="margin:0 0 5px"><a href="{{ url_for('module_page',module='documents') }}">Documents</a> / Document Details</p><h1>{{ document.title or 'Untitled document' }}</h1><p class="muted">{{ document.category or 'Document' }} · DOC-{{ '%06d'|format(document.id) }}</p></div>
          <a class="btn btn-light" href="{{ url_for('module_page',module='documents') }}">Back to Documents</a>
        </div>
        <section class="card">
          <div class="doc-info-grid">
            <div class="doc-info"><strong>Document ID</strong><span>DOC-{{ '%06d'|format(document.id) }}</span></div>
            <div class="doc-info"><strong>Employee</strong><span>{{ employee.name if employee else 'Employee unavailable' }}{% if employee and employee.employee_code %} · {{ employee.employee_code }}{% endif %}</span></div>
            <div class="doc-info"><strong>Uploaded by</strong><span>{{ uploader.name if uploader else (employee.name if employee else 'Unknown') }}</span></div>
            <div class="doc-info"><strong>Uploaded on</strong><span>{{ document.uploaded_at or '—' }}</span></div>
            <div class="doc-info"><strong>Document type</strong><span>{{ document.category or '—' }}</span></div>
            <div class="doc-info"><strong>Approval status</strong><span>{{ badge(document.status) }}</span></div>
            {% if document.status == 'Rejected' and document.rejection_comment %}<div class="doc-info"><strong>HR rejection comment</strong><span>{{ document.rejection_comment }}</span></div>{% endif %}
            <div class="doc-info"><strong>Expiry date</strong><span>{{ document.expiry_date or '—' }}</span></div>
            <div class="doc-info"><strong>Expiry status</strong><span><span class="doc-expiry {{ expiry_state|lower|replace(' ', '-') }}">{{ expiry_state }}</span></span></div>
            <div class="doc-info"><strong>Original filename</strong><span>{{ document.original_name or '—' }}</span></div>
          </div>
          <div class="doc-actions">
            <a class="btn btn-light" href="{{ url_for('document_view',record_id=document.id) }}" target="_blank" rel="noopener">View document</a>
            <a class="btn btn-light" href="{{ url_for('download_document',record_id=document.id) }}">Download</a>
            {% if can_modify('documents',document,'edit') %}<a class="btn btn-light" href="{{ url_for('edit_record',module='documents',record_id=document.id) }}">Edit details</a>{% endif %}
            {% if can_modify('documents',document,'delete') %}<form method="post" action="{{ url_for('delete_record',module='documents',record_id=document.id) }}" onsubmit="return confirm('Delete this document permanently?')" style="margin:0">{{ token() }}<button class="btn btn-red" type="submit">Delete document</button></form>{% endif %}
          </div>
          {% if admin() %}
          <div class="doc-review-forms">
            {% if document.status != 'Verified' %}<form method="post" style="margin:0">{{ token() }}<input type="hidden" name="action" value="approve"><button class="btn btn-purple" type="submit">Approve document</button></form>{% endif %}
            {% if document.status != 'Rejected' %}<form method="post" style="margin:0;min-width:min(100%,320px)">{{ token() }}<input type="hidden" name="action" value="reject"><label for="rejection_comment" style="display:block;font-weight:600;margin:0 0 6px">Reason for rejection <span class="muted">(optional)</span></label><textarea id="rejection_comment" name="rejection_comment" rows="3" maxlength="2000" placeholder="Add an optional comment for the employee" style="width:100%;margin-bottom:8px"></textarea><button class="btn btn-light" type="submit">Reject document</button></form>{% endif %}
            {% if expiry_state == 'Expired' %}<form method="post" style="margin:0">{{ token() }}<input type="hidden" name="action" value="notify_expired"><button class="btn btn-light" type="submit">Notify employee</button></form>{% endif %}
          </div>
          {% endif %}
        </section>
        <section class="card">
          <h2>Document preview</h2>
          {% if preview_image %}<img class="doc-preview-image" src="{{ url_for('document_view',record_id=document.id) }}" alt="{{ document.original_name }}">
          {% elif preview_pdf %}<iframe class="doc-preview" src="{{ url_for('document_view',record_id=document.id) }}" title="{{ document.original_name }}"></iframe>
          {% else %}<p class="muted">This file type may not preview in your browser. Use View document or Download to open it.</p><a class="btn btn-light" href="{{ url_for('download_document',record_id=document.id) }}">Download {{ document.original_name }}</a>{% endif %}
        </section>
      </main>
    """, document=document, employee=employee, uploader=uploader,
        expiry_state=expiry_state, preview_image=preview_image,
        preview_pdf=preview_pdf)


@app.route("/documents/<int:record_id>/view")
@login_required
def document_view(record_id):
    document = owned_record("documents", record_id, "view")
    audit(f"Viewed document #{record_id}")
    return send_from_directory(
        str(UPLOADS), Path(document["filename"]).name,
        as_attachment=False,
        download_name=document["original_name"]
    )


# --- EDIT RECORD (app.py L6045-L6278) ---
@app.route(
    "/module/<module>/<int:record_id>/edit",
    methods=["GET", "POST"]
)
@login_required
def edit_record(module, record_id):

    config = get_module(module)

    if request.method == "POST":
        db().execute("BEGIN IMMEDIATE")

    item = owned_record(module, record_id, "edit")

    if request.method == "POST":

        data = validate_fields(config["fields"])

        if module == "attendance":

            # Attendance date cannot be moved.
            if data["attendance_date"] != item["attendance_date"]:
                abort(400)

            # A new checkout still requires live camera.
            if bool(data.get("check_out")) != bool(item["check_out"]):
                abort(400)

            for key in ("check_in", "check_out"):

                if data.get(key) and not re.fullmatch(
                    r"[0-9]{2}:[0-9]{2}(:[0-9]{2})?",
                    data[key]
                ):
                    abort(400)

            if not field("correction_reason", 500):

                flash(
                    "Enter a reason for the attendance correction.",
                    "error"
                )

                return redirect(
                    url_for(
                        "edit_record",
                        module=module,
                        record_id=record_id
                    )
                )

        validate_record(module, data)

        if module == "attendance":
            data["check_out"] = data.get("check_out") or None

        if module == "documents" or module in WORKFLOW_MODULES:
            data["status"] = MODULES[module]["initial"]

        if module != "attendance":
            data["status"] = config["initial"]

        keys = list(data)

        sql = (
            f"UPDATE {config['table']} SET "
            + ",".join(key + "=?" for key in keys)
            + " WHERE id=?"
        )

        args = [data[key] for key in keys] + [record_id]

        if config["table"] == "employee_records":

            sql += " AND module=?"
            args.append(module)

        if not admin():

            sql += " AND user_id=?"
            args.append(g.user["id"])


        try:

            cursor = db().execute(sql, args)

            if not cursor.rowcount:

                db().rollback()
                abort(409)

            if module == "attendance":

                details = (

                    f"Attendance #{record_id}: "

                    f"{item['check_in']} / {item['check_out']} -> "

                    f"{data['check_in']} / {data['check_out']}. "

                    f"Reason: {field('correction_reason', 500)}"

                )

                db().execute(

                    "INSERT INTO audit_logs"
                    "(user_id,action,created_at) "
                    "VALUES (?,?,?)",

                    (
                        g.user["id"],
                        details,
                        stamp()
                    )

                )

            db().commit()

        except sqlite3.IntegrityError:

            db().rollback()

            flash("Record conflicts with existing data.", "error")

            return redirect(
                url_for(
                    "edit_record",
                    module=module,
                    record_id=record_id
                )
            )

        audit(f"Edited {module} record #{record_id}")

        flash("Record updated.")

        return redirect(url_for("module_page", module=module))

    return page("Edit " + config["title"], """

    <h1>{{ title }}</h1>

    <div class="card">

    <form method="post">

    {{ token() }}

    <div class="form-grid">

    {% for f in config.fields %}
    {{ input_field(
            f,
            item[f.name],
            readonly=(
                module=='attendance'
                and (
                    f.name=='attendance_date'
                    or (
                        f.name=='check_out'
                        and not item.check_out
                    )
                )
            )
        ) }}
    {% endfor %}

    </div>

    

        {% if module=='attendance' %}

        <div style="
            background:#F5F5F5;
            border:1px solid #D4D4D4;
            border-radius:8px;
            padding:15px;
            margin:15px 0;
        ">

            <strong>Attendance Correction</strong>

            <p class="muted">

                Correct existing attendance times only.
                Original camera evidence will be retained.

                A new check-out must be completed
                using the live camera.

            </p>

        </div>

        <label>Reason for correction *</label>

        <textarea
            name="correction_reason"
            maxlength="500"
            placeholder="Enter the reason for correcting attendance"
            required
        ></textarea>

        <br><br>

        {% else %}

        <p class="muted">

            Editing this record resets its review status.

        </p>

        {% endif %}

        <button class="btn">Save Changes</button>

        

    <a class="btn btn-light"
    href="{{ url_for('module_page',module=module) }}">
    Cancel
    </a>

    </form>

    </div>

    """, module=module, config=config, item=item)


# --- DELETE RECORD (app.py L6285-L6352) ---
@app.post("/module/<module>/<int:record_id>/delete")
@login_required
def delete_record(module, record_id):

    config = get_module(module)

    db().execute("BEGIN IMMEDIATE")

    item = owned_record(module, record_id, "delete")

    table = config["table"]

    sql = f"DELETE FROM {table} WHERE id=?"

    args = [record_id]

    if table == "employee_records":

        sql += " AND module=?"
        args.append(module)

    if not admin():

        sql += " AND user_id=?"
        args.append(g.user["id"])


    cursor = db().execute(sql, args)

    if not cursor.rowcount:

        db().rollback()
        abort(409)

    if module == "attendance":

        db().execute(

            "INSERT INTO audit_logs"
            "(user_id,action,created_at) "
            "VALUES (?,?,?)",

            (
                g.user["id"],

                f"Deleted attendance #{record_id} "
                f"for employee #{item['user_id']}: "
                f"{item['attendance_date']} "
                f"{item['check_in']} / {item['check_out']}",

                stamp()
            )

        )

    db().commit()

    if module == "documents":

        filename = Path(item["filename"]).name

        (UPLOADS / filename).unlink(missing_ok=True)

    audit(f"Deleted {module} record #{record_id}")

    flash("Record deleted successfully.")

    return redirect(url_for("module_page", module=module))


# --- HR APPROVALS / REVIEW RECORD (app.py L6359-L6474) ---
@app.route(
    "/module/<module>/<int:record_id>/review",
    methods=["GET", "POST"]
)
@admin_required
def review_record(module, record_id):

    config = get_module(module)

    if module == "attendance":
        abort(400)

    item = owned_record(module, record_id)

    if request.method == "POST":

        status = field("status")

        if status not in config["statuses"]:
            abort(400)

        data = {"status": status}

        if module in {"support", "tickets"}:
            data["reply"] = field("reply")

        if module == "tickets":
            data["assigned_to"] = field("assigned_to", 200)

        keys = list(data)

        save(
            f"UPDATE {config['table']} SET "
            + ",".join(key + "=?" for key in keys)
            + " WHERE id=?",
            [data[key] for key in keys] + [record_id]
        )

        decision(module, record_id, item["user_id"], status)

        flash("HR decision saved.")

        return redirect(url_for("module_page", module=module))

    return page("HR Review", """

    <h1>HR Review — {{ config.title }}</h1>

    <div class="two-columns">

    <div class="card">

    <h2>Record Information</h2>

    {% for f in config.fields %}

    <div class="activity">
    <strong>{{ f.label }}</strong>
    <p class="prewrap">{{ item[f.name] }}</p>
    </div>

    {% endfor %}

    </div>

    <div class="card">

    <h2>HR Decision</h2>

    <form method="post">

    {{ token() }}

    <div class="form-group">

    <label>Status</label>

    <select name="status">

    {% for status in config.statuses %}
    <option {{ 'selected' if item.status==status else '' }}>
    {{ status }}
    </option>
    {% endfor %}

    </select>

    </div>

    {% if module=='tickets' %}

    <div class="form-group">
    <label>Assigned Department / Officer</label>
    <input name="assigned_to" value="{{ item.assigned_to or '' }}">
    </div>

    {% endif %}

    {% if module in ['support','tickets'] %}

    <div class="form-group">
    <label>HR Response</label>
    <textarea name="reply">{{ item.reply or '' }}</textarea>
    </div>

    {% endif %}

    <button class="btn btn-purple">Save HR Decision</button>

    </form>

    </div>

    </div>

    """, config=config, item=item, module=module)
