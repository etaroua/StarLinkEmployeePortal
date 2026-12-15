from flask import redirect, url_for

from app import app
from app.core.decorators import admin_required, login_required
from app.core.permissions import require


# --- TICKETING SYSTEM 
@app.route("/CreateTicket")
@login_required
def create_ticket():

    require("tickets", "create")

    return redirect(
        url_for("module_page", module="tickets", new=1)
    )


@app.route("/AllTickets")
@login_required
def all_tickets():

    require("tickets")

    return redirect(url_for("module_page", module="tickets"))


@app.route("/TicketStatus")
@login_required
def ticket_status():

    require("tickets")

    return redirect(url_for("module_page", module="tickets"))


@app.route("/TicketApprovals")
@admin_required
def ticket_approvals():

    return redirect(
        url_for("module_page", module="tickets", status="Open")
    )
