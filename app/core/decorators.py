from functools import wraps

from flask import abort, g, redirect, url_for

from app.core.permissions import admin


# --- ROUTE DECORATORS 
def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not g.user:
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not g.user:
            return redirect(url_for("login"))

        if not admin():
            abort(403)

        return function(*args, **kwargs)

    return wrapper
