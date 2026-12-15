from app import app

# Pending cross-module import (to be wired when page() layout renderer is extracted):
# - page (app.py L3693-3710, redefined 17 more times through L50562-50624)


# --- ERROR HANDLING (app.py L8669-L8712) ---
@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
def handle_error(error):

    messages = {

        400: "Invalid request. Refresh the page and check your information.",

        403: "Access denied. Please contact Human Resources.",

        404: "The requested page or record does not exist.",

        409: "The record has changed. Refresh the page and try again.",

        413: "The uploaded file exceeds the 16 MB request limit."
    }

    return page("Access Notice", """

    <div class="card" style="max-width:650px;margin:40px auto">

    <div class="metro-icon purple" style="width:75px">
    {{ icon('lock') }}
    </div>

    <br>

    <h1>{{ error_code }}</h1>

    <p>{{ error_message }}</p>

    <a class="btn btn-purple" href="/">
    Return to Portal
    </a>

    </div>

    """,
        error_code=error.code,
        error_message=messages.get(error.code, "An error occurred.")
    ), error.code
