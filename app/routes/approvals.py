from flask import redirect, request, url_for

from app import app
from app.core.database import count, rows
from app.core.decorators import admin_required
from app.core.modules import MODULES
from app.core.ui import page 


# --- CENTRAL APPROVAL CENTER
@app.route("/approvals")
@admin_required
def approvals():

    pending = [{
        "label": "Employee Registrations",
        "value": count("""
            SELECT COUNT(*) FROM users
            WHERE role='Employee' AND status='Pending'
        """),
        "link": url_for("workforce")
    }]

    for module, config in MODULES.items():

        if module == "attendance":
            continue

        sql = (
            f"SELECT COUNT(*) FROM {config['table']} "
            "WHERE status IN ('Pending','Open')"
        )

        args = []

        if config["table"] == "employee_records":

            sql += " AND module=?"
            args.append(module)

        pending.append({
            "label": config["title"],
            "value": count(sql, args),
            "link": url_for("module_page", module=module)
        })

    return page("Approvals", """
    <style>
      .approval-page{max-width:1180px;margin:0 auto}.approval-head{display:flex;justify-content:space-between;align-items:flex-end;gap:18px;margin:8px 0 24px}.approval-head h1{font-size:28px;margin:0 0 6px}.approval-head p{margin:0;color:#667085}.approval-total{display:flex;align-items:center;gap:12px;padding:14px 18px;background:#fff;border:1px solid #e5e7eb;border-radius:12px}.approval-total b{font-size:28px}.approval-total span{font-size:12px;color:#667085}.approval-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}.approval-card{display:flex;align-items:center;gap:13px;min-height:94px;padding:17px;background:#fff;border:1px solid #e5e7eb;border-radius:12px;color:#111;text-decoration:none;box-shadow:0 2px 8px #10182808;transition:.15s}.approval-card:hover{transform:translateY(-2px);box-shadow:0 8px 18px #10182812;text-decoration:none;border-color:#cbd5e1}.approval-icon{width:42px;height:42px;display:grid;place-items:center;border-radius:11px;background:#f1eff7;color:#30254f;font-size:20px;flex:none}.approval-copy{flex:1}.approval-copy strong,.approval-copy small{display:block}.approval-copy small{margin-top:5px;color:#667085}.approval-count{font-weight:700;border-radius:18px;background:#f2f4f7;padding:6px 10px}.approval-count.pending{background:#fff4e5;color:#9a5700}.approval-arrow{color:#667085;font-size:20px}@media(max-width:650px){.approval-head{align-items:stretch;flex-direction:column}}
    </style>
    <main class="approval-page">
      <header class="approval-head"><div><h1>Central Approval Center</h1><p>Review requests, and access past decisions.</p></div><div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><a class="btn btn-light" href="{{ url_for('approval_history') }}">Approval History</a><div class="approval-total"><b>{{ pending|sum(attribute='value') }}</b><span>requests<br>awaiting review</span></div></div></header>
      <section><h2 style="font-size:16px;margin:0 0 12px">Approval queues</h2><div class="approval-grid">
      {% for item in pending %}<a class="approval-card" href="{{ item.link }}"><span class="approval-icon" aria-hidden="true">✓</span><span class="approval-copy"><strong>{{ item.label }}</strong><small>{{ 'Open requests to review' if item.value else 'No requests currently awaiting review' }}</small></span><span class="approval-count {{ 'pending' if item.value else '' }}">{{ item.value }}</span><span class="approval-arrow">›</span></a>{% endfor %}
      </div></section>
    </main>
    """, pending=pending)


def approval_data(approved_only=False, decision_filter=None):

    sql = """
        SELECT h.*,u.name AS employee_name,
        a.name AS reviewer
        FROM approval_history h
        LEFT JOIN users u ON u.id=h.employee_id
        LEFT JOIN users a ON a.id=h.decided_by
    """

    clauses = []
    args = []

    if approved_only:
        clauses.append("h.decision IN ('Approved','Verified','Completed','Resolved')")

    decision_values = {
        "Pending": ["Pending"],
        "Approved": ["Approved"],
        "Declined / Rejected": ["Declined", "Rejected"],
        "Completed": ["Completed"],
        "Other": ["Verified", "Resolved"]
    }
    values = decision_values.get(decision_filter, [])
    if values:
        clauses.append("h.decision IN (" + ",".join("?" for _ in values) + ")")
        args.extend(values)

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    return rows(sql + " ORDER BY h.id DESC", args)


APPROVAL_COLUMNS = [
    ("Module", "module"),
    ("Record ID", "record_id"),
    ("Employee", "employee_name"),
    ("Decision", "decision"),
    ("Reviewed By", "reviewer"),
    ("Date", "created_at")
]


@app.route("/approval-history")
@admin_required
def approval_history():

    selected = request.args.get("decision", "All")
    options = ["All", "Pending", "Approved", "Declined / Rejected", "Completed", "Other"]
    if selected not in options:
        selected = "All"

    filter_value = None if selected == "All" else selected
    records = [dict(item) for item in approval_data(decision_filter=filter_value)]
    for item in records:
        if item["module"] == "Employee Registration":
            item["link"] = url_for("employee_edit", user_id=item["record_id"])
        elif item["module"] in MODULES:
            item["link"] = url_for(
                "review_record", module=item["module"],
                record_id=item["record_id"]
            )
        else:
            item["link"] = url_for("approval_history", decision=selected)

    return page("Approval History", """
        <style>
          .approval-history-table tbody tr{cursor:pointer}
          .approval-history-table tbody tr:hover{background:#f6f5f8}
          .approval-history-table tbody tr:focus{outline:2px solid #493669;outline-offset:-2px}
          .approval-history-table a{color:inherit;text-decoration:none}
          .approval-history-table a:hover{text-decoration:underline}
        </style>
        <div class="page-heading" style="display:flex;align-items:flex-end;justify-content:space-between;gap:16px;flex-wrap:wrap">
          <div><h1>Approval History</h1><p class="muted">Filter past requests by decision. Select a row to open its record.</p></div>
          <a class="btn btn-light" href="{{ url_for('approvals') }}">Back to Approval Center</a>
        </div>
        <form method="get" class="card" style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap;padding:16px;margin-bottom:18px">
          <div class="form-group" style="margin:0;min-width:220px">
            <label for="approval-decision-filter">Decision</label>
            <select id="approval-decision-filter" name="decision" style="min-width:220px">
              {% for option in options %}
              <option value="{{ option }}" {{ 'selected' if selected==option else '' }}>{{ option }}</option>
              {% endfor %}
            </select>
          </div>
          <button class="btn" type="submit">Apply Filter</button>
          {% if selected != 'All' %}<a class="btn btn-light" href="{{ url_for('approval_history') }}">Clear</a>{% endif %}
        </form>
        <div class="card">
          <div class="toolbar"><h2>Requests</h2>{{ search() }}</div>
          <div class="table-wrap"><table class="approval-history-table">
            <thead><tr>{% for label,key in columns %}<th>{{ label }}</th>{% endfor %}</tr></thead>
            <tbody>
              {% for item in records %}
              <tr tabindex="0" role="link" title="Open request record" onclick="window.location.href='{{ item.link }}'" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();window.location.href='{{ item.link }}'}">
                {% for label,key in columns %}<td>{% if key == 'module' %}<a href="{{ item.link }}">{{ item[key] }}</a>{% elif key == 'decision' %}{{ badge(item[key]) }}{% else %}{{ item[key] if item[key] is not none else '—' }}{% endif %}</td>{% endfor %}
              </tr>
              {% else %}<tr><td colspan="{{ columns|length }}" class="empty">No approval records match this filter.</td></tr>{% endfor %}
            </tbody>
          </table></div>
        </div>
        """,
        records=records,
        columns=APPROVAL_COLUMNS,
        options=options,
        selected=selected
    )


@app.route("/approved")
@admin_required
def approved():
    """Keep old links working, but consolidate the view into history."""
    return redirect(url_for("approval_history", decision="Approved"))
