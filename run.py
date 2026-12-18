import sys

from config import ADMIN_EMAIL, DATABASE, LOGO_FILE, WEBSITE_LOGO_FILE
from app import app, reset_admin_password


if __name__ == "__main__":

    if "--reset-admin-password" in sys.argv:

        with app.app_context():
            reset_admin_password()

        sys.exit(0)

    print()
    print("=" * 65)
    print("       STAR LINK ENTERPRISE EMPLOYEE PORTAL")
    print("=" * 65)
    print("Website: http://127.0.0.1:5000")
    print("HR Email:", ADMIN_EMAIL)
    print("Database:", DATABASE)
    print("HR Add Employee: Enabled")
    print("Employee Access Control: Enabled")
    print("Employee Password Reset: Enabled")
    print("Individual Permissions: Enabled")
    print("Document Management: Enabled")
    print("Attendance Management: Enabled")
    print("Ticketing System: Enabled")
    print("Workforce Management: Enabled")
    print("HR Analytics: Enabled")
    print("Company Reports: Enabled")

    if LOGO_FILE.exists():
        print("STAR LINK Logo: Loaded Successfully")
    else:
        print("Logo missing: star_link_logo.png")

    if WEBSITE_LOGO_FILE.exists():
        print("STAR LINK Website Logo: Loaded Successfully")
    else:
        print("Website Logo missing: starlink-logo.png")

    print("=" * 65)
    print()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
