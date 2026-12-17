import io
import os
import re
import sqlite3

from flask import abort, flash, g, redirect, request, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash

from app import app
from app.core.database import count, db, row, rows
from app.core.decorators import admin_required, login_required
from app.core.permissions import admin
from app.core.ui import page
from app.core.utils import stamp, today, valid_date
from app.repositories.document_repository import identity_documents, store_identity_documents
from app.services.document_service import prepare_identity_document
from app.services.employee_service import (
    PROFILE_FIELDS,
    profile_required,
    required_profile_photo_exists,
)

# NOTE: profile_required is redefined later in app.py (L12495 -> L14036 -> L16709).
# Wire final profile_required override during final app/__init__.py patch wiring.


# --- REQUIRED PROFILE PHOTO & FIELD HELPERS (app.py L12524-L12631) ---
def prepare_required_profile_photo(uploaded):

    from PIL import Image, ImageOps

    if not uploaded or not uploaded.filename:

        raise ValueError(
            "Please upload your profile photograph."
        )

    raw = uploaded.read(5 * 1024 * 1024 + 1)

    if not raw:

        raise ValueError(
            "The selected photograph is empty."
        )

    if len(raw) > 5 * 1024 * 1024:

        raise ValueError(
            "Profile photograph must be smaller than 5 MB."
        )

    try:

        with Image.open(io.BytesIO(raw)) as image:

            if image.format not in ("JPEG", "PNG"):

                raise ValueError(
                    "Only JPG and PNG photographs are allowed."
                )

            if (
                image.width < 32
                or image.height < 32
                or image.width * image.height > 20_000_000
            ):

                raise ValueError(
                    "Invalid photograph dimensions."
                )

            image.load()

            image = ImageOps.exif_transpose(
                image
            ).convert("RGB")

            image.thumbnail((600, 600))

            output = io.BytesIO()

            image.save(
                output,
                format="JPEG",
                quality=85,
                optimize=True
            )

            return output.getvalue()

    except (
        OSError,
        Image.DecompressionBombError
    ) as error:

        raise ValueError(
            "Invalid photograph. Select a valid JPG or PNG image."
        ) from error


def editable_profile_field(user, key):

    # HR can edit all their employment information.

    if admin():

        return True

    # Employees can edit personal information.

    if key in ("name", "phone"):

        return True

    # Employee login email is controlled by HR.

    if key == "email":

        return False

    # Employees may provide missing employment information
    # during their initial profile setup.
    # Existing official information is controlled by HR.

    return (

        not user["profile_completed_at"]

        and not user[key]

    )


# --- PROFILE DETAILS ROUTE (app.py L12757-L13852) ---
@app.route(
    "/profile-details",
    methods=["GET", "POST"]
)
@login_required
def profile_details():

    user = g.user

    first = profile_required(user)

    values = {

        key: str(user[key] or "")

        for key, _, _, _ in PROFILE_FIELDS

    }

    editable = {

        key: editable_profile_field(user, key)

        for key, _, _, _ in PROFILE_FIELDS

    }

    errors = []

    photo_exists = required_profile_photo_exists(user["id"])

    photo_bytes = None


    # =====================================================
    # SAVE PROFILE INFORMATION
    # =====================================================

    if request.method == "POST":

        uploaded_photo = request.files.get("profile_photo")

        if uploaded_photo and uploaded_photo.filename:

            try:

                photo_bytes = prepare_required_profile_photo(
                    uploaded_photo
                )

            except ValueError as error:

                errors.append(str(error))

        elif not photo_exists:

            errors.append(
                "Your profile photograph is mandatory."
            )



        for key, label, kind, limit in PROFILE_FIELDS:

            if editable[key]:

                values[key] = request.form.get(
                    key, ""
                ).strip()

            if key != "project" and not values[key]:

                errors.append(

                    label + " is required. "
                    "Contact HR if this field is locked."

                )

            if len(values[key]) > limit:

                errors.append(
                    label + " is too long."
                )


        # COMPANY EMAIL VALIDATION

        values["email"] = values["email"].lower()

        if not re.fullmatch(

            r"[^\s@]+@[^\s@]+\.[^\s@]+",

            values["email"]

        ):

            errors.append(
                "Enter a valid company email."
            )


        # JOINING DATE VALIDATION

        if not valid_date(values["joining_date"]):

            errors.append(
                "Enter a valid joining date."
            )


        # PHONE NUMBER VALIDATION

        if (

            not re.fullmatch(
                r"\+?[0-9 ()-]{7,30}",
                values["phone"]
            )

            or not 7 <= sum(
                c.isdigit()
                for c in values["phone"]
            ) <= 15

        ):

            errors.append(
                "Enter a valid phone number."
            )


        # REQUIRE PASSWORD BEFORE CHANGING LOGIN EMAIL

        if (

            values["email"] != user["email"].lower()

            and not check_password_hash(

                user["password"],

                request.form.get(
                    "current_password", ""
                )

            )

        ):

            errors.append(

                "Enter your current password "
                "to change your login email."

            )


        # DEPARTMENT VALIDATION

        if (

            not admin()

            and editable["department"]

            and not row(

                "SELECT id FROM departments "
                "WHERE name=?",

                (values["department"],)

            )

        ):

            errors.append(

                "Enter an existing department name "
                "or contact HR."

            )


        # =================================================
        # STORE INFORMATION IN THE DATABASE
        # =================================================

        if not errors:

            connection = db()

            connection.execute(
                "BEGIN IMMEDIATE"
            )

            try:

                duplicate = connection.execute(

                    "SELECT id FROM users "
                    "WHERE id!=? AND "
                    "(lower(email)=lower(?) OR "
                    "lower(employee_code)=lower(?))",

                    (

                        user["id"],

                        values["email"],

                        values["employee_code"]

                    )

                ).fetchone()


                if duplicate:

                    errors.append(

                        "Company email or Employee ID "
                        "is already in use."

                    )

                    connection.rollback()


                else:

                    # Only permitted fields can be updated.
                    # Access role cannot be changed here.

                    keys = [

                        key

                        for key, _, _, _ in PROFILE_FIELDS

                        if editable[key]

                    ]

                    connection.execute(

                        "UPDATE users SET "

                        + ",".join(
                            key + "=?"
                            for key in keys
                        )

                        + ",profile_completed_at=? "
                        "WHERE id=?",

                        [values[key] for key in keys]

                        + [stamp(), user["id"]]

                    )


                    # Register HR-entered departments.

                    if admin():

                        connection.execute(

                            "INSERT OR IGNORE "
                            "INTO departments(name) "
                            "VALUES (?)",

                            (values["department"],)

                        )


                    # AUDIT TRAIL

                    connection.execute(

                        "INSERT INTO audit_logs "
                        "(user_id,action,created_at) "
                        "VALUES (?,?,?)",

                        (

                            user["id"],

                            "Completed or updated personal profile",

                            stamp()

                        )

                    )

                    # Save profile picture in the same transaction.

                    if photo_bytes is not None:

                        connection.execute("""

                            INSERT INTO profile_photos
                            (user_id,jpeg)

                            VALUES (?,?)

                            ON CONFLICT(user_id)
                            DO UPDATE SET jpeg=excluded.jpeg

                        """, (

                            user["id"],

                            photo_bytes

                        ))

                    connection.commit()

                    flash(

                        "Profile information "
                        "saved successfully."

                    )

                    return redirect(
                        url_for("profile")
                    )


            except sqlite3.IntegrityError:

                connection.rollback()

                errors.append(

                    "Email or Employee ID "
                    "is already in use."

                )


            except Exception:

                connection.rollback()

                raise


    # =====================================================
    # PROFESSIONAL PROFILE FORM
    # =====================================================

    return page(

        "Complete Profile" if first else "Edit Profile",

        """

        <style>

        .profile-setup-heading {

            background: linear-gradient(
                120deg,
                #30254f,
                #51416e
            );

            color: white;
            padding: 30px;
            border-radius: 10px;
            margin-bottom: 24px;

        }

        .profile-setup-heading h1 {

            color: white;
            font-size: 27px;
            margin-bottom: 10px;

        }

        .profile-setup-heading p {

            color: #e2dced;
            margin: 0;

        }

        .profile-setup-form {

            max-width: 1100px;
            margin: 0 auto;

        }

        .profile-setup-grid {

            display: grid;

            grid-template-columns:
                repeat(2, minmax(0, 1fr));

            gap: 22px;

        }

        .profile-setup-field {

            min-width: 0;

        }

        .profile-setup-field label {

            display: block;
            margin-bottom: 9px;
            font-weight: 650;
            color: #17191d;

        }

        .profile-setup-field input {

            width: 100%;
            height: 48px;
            border: 1px solid #d8d8e2;
            border-radius: 7px;
            background: #ffffff;
            padding: 12px 14px;

        }

        .profile-setup-field input:focus {

            border-color: #7754ac;
            outline: none;

        }

        .profile-setup-field small {

            display: block;
            margin-top: 6px;

        }

        .profile-setup-field input[readonly] {

            background: #f3f1f7;
            color: #555555;

        }

        .required-star {

            color: #c63245;

        }

        .profile-setup-note {

            background: #f3f0f9;
            border: 1px solid #ded6ed;
            border-radius: 8px;
            padding: 16px;
            color: #30254f;
            margin: 20px 0;

        }

        .profile-setup-error {

            background: #fff0f0;
            border: 1px solid #f2c8cd;
            color: #b42318;
            border-radius: 7px;
            padding: 12px;

        }

        .profile-setup-actions {

            display: flex;
            justify-content: flex-end;
            flex-wrap: wrap;
            gap: 12px;
            border-top: 1px solid #e5e5ec;
            padding-top: 22px;
            margin-top: 26px;

        }

        @media (max-width: 650px) {

            .profile-setup-grid {

                grid-template-columns: 1fr;

            }

            .profile-setup-heading {

                padding: 22px;

            }

            .profile-setup-actions .btn {

                width: 100%;

            }

        }

        </style>


        <div class="profile-setup-form">

            <div class="profile-setup-heading">

                <h1>

                    {{ 'Complete Your Profile'
                       if first
                       else 'Edit Profile Information' }}

                </h1>

                <p>

                    {% if first %}

                        Welcome to STAR LINK.
                        Complete your employment information
                        before accessing your workspace.

                    {% else %}

                        Update your personal and
                        employment information.

                    {% endif %}

                </p>

            </div>


            <div class="card">

                <h2>Employment Information</h2>

                <p class="muted">

                    Fields marked with * are mandatory.

                </p>

                <div class="profile-setup-note">

                    Please provide accurate employment
                    information. Your profile details
                    will be saved to your account.

                </div>


                {% for error in errors %}

                    <p class="profile-setup-error"
                       role="alert">

                        {{ error }}

                    </p>

                {% endfor %}


                <form method="post" enctype="multipart/form-data">

                    {{ token() }}

                    

<style>

.profile-photo-section {

    background: #f8f7fb;
    border: 1px solid #dedbe7;
    border-radius: 12px;
    padding: 26px;
    margin-bottom: 28px;
    text-align: center;

}

.profile-photo-preview {

    width: 115px;
    height: 115px;
    border-radius: 50%;
    object-fit: cover;
    object-position: center;
    border: 4px solid #ded6ed;
    display: block;
    margin: 0 auto 15px;

}

.profile-photo-placeholder {

    width: 115px;
    height: 115px;
    border-radius: 50%;
    background: #e8e3f1;
    color: #7754ac;
    display: grid;
    place-items: center;
    font-size: 40px;
    margin: 0 auto 15px;

}

.profile-photo-upload {

    max-width: 420px;
    margin: 15px auto;

}

.profile-photo-upload input {

    width: 100%;
    background: white;
    border: 1px dashed #a99bc5;
    padding: 13px;
    border-radius: 8px;

}

.profile-photo-upload input::file-selector-button {

    border: none;
    background: #30254f;
    color: white;
    padding: 10px 14px;
    border-radius: 6px;
    margin-right: 10px;
    cursor: pointer;

}

.profile-photo-section h2 {

    margin: 8px 0;

}

.profile-photo-section p {

    margin: 8px 0;

}

.profile-photo-required {

    color: #c63245;
    font-weight: 700;

}

.profile-photo-saved {

    color: #347c49;
    font-weight: 650;

}

</style>


<div class="profile-photo-section">

    <img

        id="required-profile-preview"

        class="profile-photo-preview"

        alt="Selected profile photograph"

        hidden

    >

    <div

        id="required-profile-placeholder"

        class="profile-photo-placeholder"

    >

        &#128100;

    </div>

    <h2>

        Profile Photograph

        <span class="profile-photo-required">

            *

        </span>

    </h2>

    {% if photo_exists %}

        <p class="profile-photo-saved">

            Profile photograph already saved.

        </p>

        <p class="muted">

            Upload another photograph if you want to change it.

        </p>

    {% else %}

        <p class="muted">

            You must upload your profile photograph
            before entering the workspace.

        </p>

    {% endif %}


    <div class="profile-photo-upload">

        <label for="mandatory-profile-photo">

            {{ 'Change Profile Photograph'
               if photo_exists
               else 'Upload Profile Photograph' }}

        </label>

        <input

            type="file"

            id="mandatory-profile-photo"

            name="profile_photo"

            accept="image/jpeg,image/png"

            {% if not photo_exists %}

                required

            {% endif %}

        >

    </div>

    <p class="muted">

        Accepted formats: JPG and PNG.
        Maximum file size: 5 MB.

    </p>

    <p

        id="profile-photo-message"

        role="status"

        class="profile-photo-saved"

    ></p>

</div>


<script>

(() => {

    const input = document.getElementById(
        "mandatory-profile-photo"
    );

    const preview = document.getElementById(
        "required-profile-preview"
    );

    const placeholder = document.getElementById(
        "required-profile-placeholder"
    );

    const message = document.getElementById(
        "profile-photo-message"
    );

    let previewURL = null;

    input.addEventListener("change", () => {

        input.setCustomValidity("");

        message.textContent = "";

        if (previewURL) {

            URL.revokeObjectURL(previewURL);

            previewURL = null;

        }

        preview.hidden = true;

        placeholder.hidden = false;

        const file = input.files[0];

        if (!file) {

            preview.removeAttribute("src");

            return;

        }

        if (
            !["image/jpeg", "image/png"].includes(
                file.type
            )
        ) {

            input.value = "";

            message.textContent =
                "Select a JPG or PNG photograph.";

            return;

        }

        if (file.size > 5 * 1024 * 1024) {

            input.value = "";

            message.textContent =
                "Photograph must be smaller than 5 MB.";

            return;

        }

        previewURL = URL.createObjectURL(file);

        preview.src = previewURL;

        preview.hidden = false;

        placeholder.hidden = true;

        message.textContent =
            "Photograph selected successfully.";

    });

})();

</script>


<div class="profile-setup-grid">


                        {% for key,label,kind,limit in fields %}

                            <div class="profile-setup-field">

                                <label for="profile-{{ key }}">

                                    {{ label }}

                                    {% if key != 'project' %}

                                        <span class="required-star">

                                            *

                                        </span>

                                    {% endif %}

                                </label>


                                <input

                                    id="profile-{{ key }}"

                                    name="{{ key }}"

                                    type="{{ kind }}"

                                    maxlength="{{ limit }}"

                                    value="{{ values[key] }}"

                                    placeholder="Enter {{ label }}"

                                    {% if key != 'project' %}

                                        required

                                    {% endif %}

                                    {% if not editable[key] %}

                                        readonly

                                    {% endif %}

                                >


                                {% if not editable[key] %}

                                    <small class="muted">

                                        Managed by HR

                                    </small>

                                {% endif %}


                                {% if key == 'project' %}

                                    <small class="muted">

                                        Leave empty if no project
                                        is currently assigned.

                                    </small>

                                {% endif %}

                            </div>

                        {% endfor %}


                        <!-- PROTECTED ACCESS ROLE -->

                        <div class="profile-setup-field">

                            <label>Access Role</label>

                            <input

                                value="{{ g.user.role }}"

                                readonly

                            >

                            <small class="muted">

                                Access roles are controlled by HR.

                            </small>

                        </div>


                        {% if admin() %}

                            <div class="profile-setup-field">

                                <label>

                                    Current Password

                                </label>

                                <input

                                    name="current_password"

                                    type="password"

                                    autocomplete="current-password"

                                    placeholder="Required if changing email"

                                >

                                <small class="muted">

                                    Only required when changing
                                    your login email.

                                </small>

                            </div>

                        {% endif %}

                    </div>


                    <div class="profile-setup-actions">

                        {% if not first %}

                            <a

                                class="btn btn-light"

                                href="{{ url_for('profile') }}"

                            >

                                Cancel

                            </a>

                        {% endif %}


                        <button

                            type="submit"

                            class="btn btn-purple"

                        >

                            {{ 'Save Profile & Continue'
                               if first
                               else 'Save Changes' }}

                        </button>

                    </div>

                </form>

            </div>

        </div>

        """,

        first=first,

        fields=PROFILE_FIELDS,

        values=values,

        editable=editable,

        errors=errors,
        photo_exists=photo_exists

    )


# --- MANAGED PROFILE CONSTANTS & HELPERS (app.py L13995-L14373) ---
MANAGED_PROFILE_FIELDS = (

    ("name", "Full Name", "text", 150),

    ("email", "Company Email", "email", 200),

    ("employee_code", "Employee ID", "text", 60),

    ("designation", "Designation", "text", 150),

    ("department", "Department", "text", 150),

    ("project", "Assigned Project", "text", 200),

    ("joining_date", "Joining Date", "date", 10),

    ("phone", "Phone Number", "tel", 30)

)


def managed_photo_exists(uid):

    return bool(row("""

        SELECT user_id
        FROM profile_photos
        WHERE user_id=?
        AND length(jpeg)>0

    """, (uid,)))


def managed_profile_photo(uploaded):

    raw = uploaded.read(5 * 1024 * 1024 + 1)

    if not raw:

        raise ValueError(
            "The selected photograph is empty."
        )

    if len(raw) > 5 * 1024 * 1024:

        raise ValueError(
            "Profile photograph must not exceed 5 MB."
        )

    try:

        with Image.open(io.BytesIO(raw)) as image:

            if image.format not in ("JPEG", "PNG"):

                raise ValueError(
                    "Only JPG and PNG images are allowed."
                )

            if (
                image.width < 32
                or image.height < 32
                or image.width * image.height > 20_000_000
            ):

                raise ValueError(
                    "Invalid photograph dimensions."
                )

            image.load()

            image = ImageOps.exif_transpose(
                image
            ).convert("RGB")

            image.thumbnail((600, 600))

            result = io.BytesIO()

            image.save(
                result,
                format="JPEG",
                quality=85
            )

            return result.getvalue()

    except (
        OSError,
        Image.DecompressionBombError
    ) as error:

        raise ValueError(
            "Select a valid JPG or PNG photograph."
        ) from error


MANAGED_PROFILE_STYLE = """

<style>

.mp-heading {

    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 14px;
    margin-bottom: 22px;

}

.mp-banner {

    background: linear-gradient(
        120deg,
        #30254f,
        #51416e
    );

    color: white;
    padding: 30px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 24px;
    margin-bottom: 24px;

}

.mp-banner h2 {

    color: white;
    font-size: 26px;
    margin: 0 0 8px;

}

.mp-banner p {

    color: #e4ddee;
    margin: 6px 0;

}

.mp-photo {

    width: 110px;
    height: 110px;
    object-fit: cover;
    border-radius: 50%;
    display: block;
    border: 3px solid #ded6ed;

}

.mp-placeholder {

    width: 110px;
    height: 110px;
    background: #e9e4f1;
    color: #30254f;
    display: grid;
    place-items: center;
    font-size: 38px;
    font-weight: 700;
    border-radius: 50%;

}

.mp-grid {

    display: grid;
    grid-template-columns:
        repeat(3, minmax(0, 1fr));

    gap: 18px;

}

.mp-detail {

    background: #f7f6fa;
    border: 1px solid #dedde7;
    border-radius: 8px;
    padding: 18px;
    min-width: 0;

}

.mp-detail span {

    display: block;
    color: #667080;
    font-size: 13px;
    margin-bottom: 8px;

}

.mp-detail strong {

    color: #17191d;
    font-size: 16px;
    overflow-wrap: anywhere;

}

.mp-form-grid {

    display: grid;
    grid-template-columns:
        repeat(2, minmax(0, 1fr));

    gap: 22px;

}

.mp-form-grid input {

    width: 100%;
    padding: 13px;
    min-height: 45px;
    border: 1px solid #d8d8e2;
    border-radius: 7px;

}

.mp-photo-box {

    background: #f8f7fb;
    border: 1px solid #dedbe7;
    border-radius: 10px;
    padding: 24px;
    margin-bottom: 25px;
    text-align: center;

}

.mp-photo-box img,
.mp-photo-box .mp-placeholder {

    margin: 0 auto 15px;

}

.mp-upload {

    max-width: 430px;
    margin: 15px auto;

}

.mp-actions {

    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 10px;
    border-top: 1px solid #e1e1e8;
    margin-top: 25px;
    padding-top: 20px;

}

.mp-error {

    background: #fff0f0;
    color: #b42318;
    border: 1px solid #efc7cc;
    padding: 12px;
    border-radius: 7px;

}

.mp-table td {

    white-space: normal !important;
    vertical-align: middle !important;
    padding: 15px !important;

}

.mp-table th {

    background: #f3f1f7;
    color: #30254f;

}

.mp-table .inline {

    gap: 8px;

}

.mp-search {

    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 20px;

}

.mp-search input {

    max-width: 550px;

}

@media (max-width: 900px) {

    .mp-grid {

        grid-template-columns:
            repeat(2, minmax(0, 1fr));

    }

}

@media (max-width: 600px) {

    .mp-grid,
    .mp-form-grid {

        grid-template-columns: 1fr;

    }

    .mp-banner {

        padding: 20px;

    }

    .mp-actions .btn {

        width: 100%;

    }

}

</style>

"""


# --- IDENTITY SUBMISSION HELPERS (app.py L16820-L16897, L16972-L16976) ---
def validate_identity_submission(
    current_documents,
    mandatory,
    errors
):

    uploads = []

    for document in current_documents:

        key = document["key"]

        uploaded = request.files.get(
            "identity_file_" + key
        )

        expiry = request.form.get(

            "identity_expiry_" + key,

            ""

        ).strip()

        if uploaded and uploaded.filename:

            if not valid_date(expiry) or expiry < today():

                errors.append(

                    document["label"]

                    + ": Enter a valid, unexpired expiry date."

                )

                continue

            try:

                prepared = prepare_identity_document(uploaded)

                prepared["category"] = document["category"]

                prepared["expiry"] = expiry

                uploads.append(prepared)

            except ValueError as error:

                errors.append(

                    document["label"] + ": " + str(error)

                )

        elif mandatory and not document["valid"]:

            errors.append(

                document["label"]

                + " and its expiry date are mandatory."

            )

        elif expiry and expiry != document["expiry"]:

            errors.append(

                document["label"]

                + ": Upload the renewed document "
                  "when changing its expiry date."

            )

    return uploads


def cleanup_identity_files(files):

    for file in files:

        file.unlink(missing_ok=True)


# --- COUNTRY NORMALIZATION (app.py L22315, L22322-L22382) ---
SL_COUNTRIES = ['Afghanistan', 'Albania', 'Algeria', 'American Samoa', 'Andorra', 'Angola', 'Anguilla', 'Antarctica', 'Antigua and Barbuda', 'Argentina', 'Armenia', 'Aruba', 'Australia', 'Austria', 'Azerbaijan', 'Bahamas', 'Bahrain', 'Bangladesh', 'Barbados', 'Belarus', 'Belgium', 'Belize', 'Benin', 'Bermuda', 'Bhutan', 'Bolivia', 'Bonaire, Sint Eustatius and Saba', 'Bosnia and Herzegovina', 'Botswana', 'Bouvet Island', 'Brazil', 'British Indian Ocean Territory', 'British Virgin Islands', 'Brunei', 'Bulgaria', 'Burkina Faso', 'Burundi', 'Cabo Verde', 'Cambodia', 'Cameroon', 'Canada', 'Cayman Islands', 'Central African Republic', 'Chad', 'Chile', 'China', 'Christmas Island', 'Cocos (Keeling) Islands', 'Colombia', 'Comoros', 'Congo', 'Cook Islands', 'Costa Rica', 'Croatia', 'Cuba', 'Curaçao', 'Cyprus', 'Czechia', "Côte d'Ivoire", 'Democratic Republic of the Congo', 'Denmark', 'Djibouti', 'Dominica', 'Dominican Republic', 'Ecuador', 'Egypt', 'El Salvador', 'Equatorial Guinea', 'Eritrea', 'Estonia', 'Eswatini', 'Ethiopia', 'Falkland Islands', 'Faroe Islands', 'Fiji', 'Finland', 'France', 'French Guiana', 'French Polynesia', 'French Southern Territories', 'Gabon', 'Gambia', 'Georgia', 'Germany', 'Ghana', 'Gibraltar', 'Greece', 'Greenland', 'Grenada', 'Guadeloupe', 'Guam', 'Guatemala', 'Guernsey', 'Guinea', 'Guinea-Bissau', 'Guyana', 'Haiti', 'Heard Island and McDonald Islands', 'Honduras', 'Hong Kong', 'Hungary', 'Iceland', 'India', 'Indonesia', 'Iran', 'Iraq', 'Ireland', 'Isle of Man', 'Israel', 'Italy', 'Jamaica', 'Japan', 'Jersey', 'Jordan', 'Kazakhstan', 'Kenya', 'Kiribati', 'Kuwait', 'Kyrgyzstan', 'Laos', 'Latvia', 'Lebanon', 'Lesotho', 'Liberia', 'Libya', 'Liechtenstein', 'Lithuania', 'Luxembourg', 'Macao', 'Madagascar', 'Malawi', 'Malaysia', 'Maldives', 'Mali', 'Malta', 'Marshall Islands', 'Martinique', 'Mauritania', 'Mauritius', 'Mayotte', 'Mexico', 'Micronesia', 'Moldova', 'Monaco', 'Mongolia', 'Montenegro', 'Montserrat', 'Morocco', 'Mozambique', 'Myanmar', 'Namibia', 'Nauru', 'Nepal', 'Netherlands', 'New Caledonia', 'New Zealand', 'Nicaragua', 'Niger', 'Nigeria', 'Niue', 'Norfolk Island', 'North Korea', 'North Macedonia', 'Northern Mariana Islands', 'Norway', 'Oman', 'Pakistan', 'Palau', 'Palestine', 'Panama', 'Papua New Guinea', 'Paraguay', 'Peru', 'Philippines', 'Pitcairn', 'Poland', 'Portugal', 'Puerto Rico', 'Qatar', 'Romania', 'Russia', 'Rwanda', 'Réunion', 'Saint Barthélemy', 'Saint Helena, Ascension and Tristan da Cunha', 'Saint Kitts and Nevis', 'Saint Lucia', 'Saint Martin', 'Saint Pierre and Miquelon', 'Saint Vincent and the Grenadines', 'Samoa', 'San Marino', 'Sao Tome and Principe', 'Saudi Arabia', 'Senegal', 'Serbia', 'Seychelles', 'Sierra Leone', 'Singapore', 'Sint Maarten', 'Slovakia', 'Slovenia', 'Solomon Islands', 'Somalia', 'South Africa', 'South Georgia and the South Sandwich Islands', 'South Korea', 'South Sudan', 'Spain', 'Sri Lanka', 'Sudan', 'Suriname', 'Svalbard and Jan Mayen', 'Sweden', 'Switzerland', 'Syria', 'Taiwan', 'Tajikistan', 'Tanzania', 'Thailand', 'Timor-Leste', 'Togo', 'Tokelau', 'Tonga', 'Trinidad and Tobago', 'Tunisia', 'Turkmenistan', 'Turks and Caicos Islands', 'Tuvalu', 'Türkiye', 'U.S. Virgin Islands', 'Uganda', 'Ukraine', 'United Arab Emirates', 'United Kingdom', 'United States', 'United States Minor Outlying Islands', 'Uruguay', 'Uzbekistan', 'Vanuatu', 'Vatican City', 'Venezuela', 'Vietnam', 'Wallis and Futuna', 'Western Sahara', 'Yemen', 'Zambia', 'Zimbabwe', 'Åland Islands']


def sl_normalize_country(value):

    value = str(value or "").strip()

    aliases = {

        "indian": "India",

        "pakistani": "Pakistan",

        "bangladeshi": "Bangladesh",

        "filipino": "Philippines",

        "filipina": "Philippines",

        "emirati": "United Arab Emirates",

        "uae": "United Arab Emirates",

        "british": "United Kingdom",

        "uk": "United Kingdom",

        "american": "United States",

        "usa": "United States",

        "egyptian": "Egypt",

        "nepali": "Nepal",

        "nepalese": "Nepal",

        "sri lankan": "Sri Lanka",

        "turkey": "Türkiye",

        "russian federation": "Russia",

        "viet nam": "Vietnam",

        "syrian arab republic": "Syria"

    }

    value = aliases.get(
        value.casefold(),
        value
    )

    for country in SL_COUNTRIES:

        if country.casefold() == value.casefold():

            return country

    # Unknown legacy entries must be corrected
    # using the nationality dropdown.

    return ""


# --- MANAGED PROFILE EDITOR (app.py L14380-L15765) ---
@login_required
def managed_profile_editor(uid=None):

    actor = g.user

    target_id = uid if uid is not None else actor["id"]

    own_profile = target_id == actor["id"]

    # Only HR can access another employee's editor.

    if not own_profile and not admin():

        abort(403)

    employee = row(

        "SELECT * FROM users WHERE id=?",

        (target_id,)

    )

    if not employee:

        abort(404)

    first = own_profile and profile_required(employee)

    photo_exists = managed_photo_exists(target_id)

    values = {

        key: str(employee[key] or "")

        for key, label, kind, limit
        in MANAGED_PROFILE_FIELDS

    }

    values["nationality"] = sl_normalize_country(
        values.get("nationality", "")
    )

    errors = []

    photo_bytes = None

    current_identity_documents = identity_documents(target_id)

    identity_mandatory = (

        own_profile

        and not employee["identity_profile_v2_completed_at"]

    )

    pending_identity_uploads = []

    created_identity_files = []

    identity_committed = False

    # Employees must complete all required fields.
    # HR can prepare an incomplete new employee account
    # before that employee finishes onboarding.

    require_complete = (

        own_profile

        or bool(employee["profile_completed_at"])

    )

    if request.method == "POST":

        # =================================================
        # VALIDATE PERSONAL AND EMPLOYMENT INFORMATION
        # =================================================

        for key, label, kind, limit in MANAGED_PROFILE_FIELDS:

            values[key] = request.form.get(
                key, ""
            ).strip()

            mandatory = (

                key in ("name", "email")

                or (
                    require_complete
                    and key != "project"
                )

            )

            if mandatory and not values[key]:

                errors.append(
                    label + " is required."
                )

            if len(values[key]) > limit:

                errors.append(
                    label + " is too long."
                )

        values["nationality"] = sl_normalize_country(
            values.get("nationality", "")
        )

        if values["nationality"] not in SL_COUNTRIES:

            errors.append(
                "Please select a valid nationality."
            )

        values["email"] = values["email"].lower()

        if not re.fullmatch(

            r"[^\s@]+@[^\s@]+\.[^\s@]+",

            values["email"]

        ):

            errors.append(
                "Enter a valid company email."
            )

        if (

            values["joining_date"]

            and not valid_date(
                values["joining_date"]
            )

        ):

            errors.append(
                "Enter a valid joining date."
            )

        if values["phone"]:

            if (

                not re.fullmatch(
                    r"\+?[0-9 ()-]{7,30}",
                    values["phone"]
                )

                or not 7 <= sum(
                    c.isdigit()
                    for c in values["phone"]
                ) <= 15

            ):

                errors.append(
                    "Enter a valid phone number."
                )


        # =================================================
        # PROTECT LOGIN EMAIL CHANGES
        # =================================================

        if values["email"] != employee["email"].lower():

            if not check_password_hash(

                actor["password"],

                request.form.get(
                    "current_password", ""
                )

            ):

                errors.append(

                    "Enter your own current password "
                    "to change the login email."

                )


        # =================================================
        # VALIDATE PROFILE PHOTOGRAPH
        # =================================================

        uploaded = request.files.get(
            "profile_photo"
        )

        if uploaded and uploaded.filename:

            try:

                photo_bytes = managed_profile_photo(
                    uploaded
                )

            except ValueError as error:

                errors.append(str(error))

        elif own_profile and not photo_exists:

            errors.append(
                "Your profile photograph is mandatory."
            )


        # =================================================
        # VALIDATE DEPARTMENT
        # =================================================

        if not admin() and values["department"]:

            if not row(

                "SELECT id FROM departments "
                "WHERE name=?",

                (values["department"],)

            ):

                errors.append(

                    "Select an existing department "
                    "or contact HR."

                )


        # =================================================
        # SAVE PROFILE TO DATABASE
        # =================================================

        pending_identity_uploads = validate_identity_submission(

            current_identity_documents,

            identity_mandatory,

            errors

        )

        if not errors:

            connection = db()

            connection.execute("BEGIN IMMEDIATE")

            try:

                duplicate = connection.execute("""

                    SELECT id
                    FROM users
                    WHERE id != ?

                    AND (

                        lower(email)=lower(?)

                        OR (

                            ? != ''

                            AND lower(employee_code)=lower(?)

                        )

                    )

                """, (

                    target_id,

                    values["email"],

                    values["employee_code"],

                    values["employee_code"]

                )).fetchone()

                if duplicate:

                    errors.append(

                        "This email or Employee ID "
                        "is already assigned to another account."

                    )

                    connection.rollback()

                else:

                    keys = [

                        key

                        for key, label, kind, limit
                        in MANAGED_PROFILE_FIELDS

                    ]

                    changed = [

                        key for key in keys

                        if values[key] != str(employee[key] or "")

                    ]

                    sql = (

                        "UPDATE users SET "

                        + ",".join(
                            key + "=?" for key in keys
                        )

                    )

                    parameters = [

                        values[key] for key in keys

                    ]

                    # Only the employee's own completed
                    # submission marks onboarding information
                    # as personally completed.

                    if own_profile:

                        sql += ",profile_completed_at=?"

                        parameters.append(stamp())

                    sql += " WHERE id=?"

                    parameters.append(target_id)

                    connection.execute(
                        sql,
                        parameters
                    )


                    # =================================================
                    # SAVE PROFILE PHOTO
                    # =================================================

                    if photo_bytes is not None:

                        connection.execute("""

                            INSERT INTO profile_photos
                            (user_id,jpeg)

                            VALUES (?,?)

                            ON CONFLICT(user_id)

                            DO UPDATE SET jpeg=excluded.jpeg

                        """, (

                            target_id,

                            photo_bytes

                        ))

                        changed.append("profile_photo")


                    # HR can register a new department.

                    if admin() and values["department"]:

                        connection.execute("""

                            INSERT OR IGNORE
                            INTO departments(name)
                            VALUES (?)

                        """, (

                            values["department"],

                        ))


                    # =================================================
                    # RECORD WHO EDITED THE PROFILE
                    # =================================================

                    connection.execute("""

                        INSERT INTO audit_logs

                        (user_id,action,created_at)

                        VALUES (?,?,?)

                    """, (

                        actor["id"],

                        f"Updated profile for employee "
                        f"#{target_id}. Changed fields: "
                        + ", ".join(changed),

                        stamp()

                    ))

                    store_identity_documents(

                        connection,

                        target_id,

                        pending_identity_uploads,

                        created_identity_files

                    )

                    if pending_identity_uploads:

                        connection.execute(

                            "INSERT INTO audit_logs "
                            "(user_id,action,created_at) "
                            "VALUES (?,?,?)",

                            (

                                actor["id"],

                                f"Updated identity documents "
                                f"for employee #{target_id}",

                                stamp()

                            )

                        )

                    if own_profile:

                        connection.execute("""

                            UPDATE users

                            SET identity_profile_v2_completed_at=
                                COALESCE(
                                    identity_profile_v2_completed_at,
                                    ?
                                )

                            WHERE id=?

                        """, (

                            stamp(),

                            target_id

                        ))

                    connection.commit()

                    identity_committed = True

                    flash(
                        "Profile information saved successfully."
                    )

                    if own_profile:

                        return redirect(

                            url_for(
                                "dashboard" if first else "profile"
                            )

                        )

                    return redirect(

                        url_for(
                            "hr_employee_profile",
                            uid=target_id
                        )

                    )

            except sqlite3.IntegrityError:

                connection.rollback()

                if not identity_committed:

                    cleanup_identity_files(created_identity_files)

                errors.append(
                    "Email or Employee ID already exists."
                )

            except Exception:

                connection.rollback()

                if not identity_committed:

                    cleanup_identity_files(created_identity_files)

                raise


    # =====================================================
    # EMPLOYEE PROFILE EDIT FORM
    # =====================================================

    departments = rows("""

        SELECT name
        FROM departments
        ORDER BY name

    """)

    return page(

        "Complete Profile" if first else "Edit Profile",

        MANAGED_PROFILE_STYLE + """

        <div class="mp-heading">

            <div>

                <h1>

                    {{ 'Complete Your Profile'
                       if first
                       else 'Edit Profile Information' }}

                </h1>

                <p class="muted">

                    {{ employee.name }}

                    ·

                    {{ employee.employee_code or 'New Employee' }}

                </p>

            </div>

            {% if not own_profile %}

                <a
                    class="btn btn-light"
                    href="{{ url_for('hr_employee_profiles') }}"
                >

                    Back to Employee Profiles

                </a>

            {% endif %}

        </div>


        <div class="card">

            {% for error in errors %}

                <p class="mp-error" role="alert">

                    {{ error }}

                </p>

            {% endfor %}


            <form

                method="post"

                enctype="multipart/form-data"

            >

                {{ token() }}


                <!-- PROFILE PHOTO -->

                <div class="mp-photo-box">

                    {% if photo_exists and not first %}

                        <img

                            class="mp-photo"

                            id="mp-preview"

                            src="{{ url_for(
                                'profile_picture',
                                uid=employee.id
                            ) }}"

                            alt="Profile photograph"

                        >

                    {% else %}

                        <div

                            class="mp-placeholder"

                            id="mp-placeholder"

                        >

                            {{ employee.name[:1]|upper }}

                        </div>

                        <img

                            class="mp-photo"

                            id="mp-preview"

                            alt="Profile photograph"

                            hidden

                        >

                    {% endif %}


                    <h2>Profile Photograph *</h2>

                    <p class="muted">

                        {{ 'Change your existing photograph.'
                           if photo_exists
                           else 'Upload a profile photograph.' }}

                    </p>

                    <div class="mp-upload">

                        <input

                            type="file"

                            name="profile_photo"

                            id="mp-file"

                            accept="image/jpeg,image/png"

                            {% if own_profile and not photo_exists %}

                                required

                            {% endif %}

                        >

                    </div>

                    <p class="muted">

                        JPG or PNG. Maximum 5 MB.

                    </p>

                </div>


                <!-- EMPLOYMENT INFORMATION -->

                <h2>Employment Information</h2>

                <p class="muted">

                    Fields marked with * are required.

                </p>

                <div class="mp-form-grid">

                    {% for key,label,kind,limit in fields %}

                        <div>

                            {% set mandatory =
                                key in ['name','email']
                                or (require_complete and key!='project')
                            %}

                            <label for="mp-{{ key }}">

                                {{ label }}

                                {% if mandatory %}

                                    <span style="color:#c63245">

                                        *

                                    </span>

                                {% endif %}

                            </label>


                            

{% if key == 'nationality' %}

    <select

        name="nationality"

        id="mp-nationality"

        required

        class="sl-country-select"

    >

        <option value="">

            Select Nationality

        </option>

        {% for country in sl_countries %}

            <option

                value="{{ country }}"

                {{ 'selected'
                   if values[key] == country
                   else '' }}

            >

                {{ country }}

            </option>

        {% endfor %}

    </select>

{% elif key == 'department' and not admin() %}



                                <select

                                    name="{{ key }}"

                                    id="mp-{{ key }}"

                                    {% if mandatory %}required{% endif %}

                                >

                                    <option value="">

                                        Select Department

                                    </option>

                                    {% for department in departments %}

                                        <option

                                            value="{{ department.name }}"

                                            {{ 'selected'
                                                if values[key]==department.name
                                                else '' }}

                                        >

                                            {{ department.name }}

                                        </option>

                                    {% endfor %}

                                </select>

                            {% else %}

                                <input

                                    name="{{ key }}"

                                    id="mp-{{ key }}"

                                    type="{{ kind }}"

                                    value="{{ values[key] }}"

                                    maxlength="{{ limit }}"

                                    placeholder="Enter {{ label }}"

                                    {% if mandatory %}required{% endif %}

                                >

                            {% endif %}


                            {% if key == 'project' %}

                                <small class="muted">

                                    Optional

                                </small>

                            {% endif %}

                        </div>

                    {% endfor %}


                    <!-- ACCESS ROLE IS PROTECTED -->

                    <div>

                        <label>Access Role</label>

                        <input

                            value="{{ employee.role }}"

                            readonly

                            style="background:#f3f1f7"

                        >

                        <small class="muted">

                            Managed separately by HR.

                        </small>

                    </div>


                    <!-- PASSWORD FOR EMAIL CHANGES -->

                    <div>

                        <label>Your Current Password</label>

                        <input

                            name="current_password"

                            type="password"

                            autocomplete="current-password"

                            placeholder="Required only for email changes"

                        >

                        <small class="muted">

                            Required only when changing the login email.

                        </small>

                    </div>

                </div>


                

<!-- MANDATORY PERSONAL DOCUMENTS -->

    <!-- STAR LINK DOCUMENT NAVIGATION WARNING -->

    {% if identity_navigation_warning and first %}

        <script>

        window.addEventListener("load", function () {

            {% set missing_docs =
                current_identity_documents
                | rejectattr('valid')
                | list
            %}

            {% if identity_mandatory and missing_docs %}

                window.alert(

                    "Complete Your Profile\n\n" +

                    "Please upload all mandatory documents " +

                    "and enter their expiry dates before " +

                    "accessing another page."

                );

            {% else %}

                window.alert(

                    "Complete Your Profile\n\n" +

                    "Please complete all mandatory profile " +

                    "information before continuing."

                );

            {% endif %}

        }, {once: true});

        </script>

    {% endif %}

    





<div class="sl-document-section">

    <h2>Identity & Insurance Documents</h2>

    <p class="muted">

        Upload your required documents and expiry dates.
        Previously saved documents do not need to be uploaded again.

    </p>

    <div class="table-wrap">

        <table class="sl-document-table">

            <thead>

                <tr>

                    <th>Document</th>

                    <th>Saved Expiry Date</th>

                    <th>Verification Status</th>

                    <th>Upload / Renew Document</th>

                    <th>Document Copy</th>

                </tr>

            </thead>

            <tbody>

                {% for doc in current_identity_documents %}

                {% set must_upload =
                    identity_mandatory and not doc.valid
                %}

                {% set show_renewal =
                    doc.available and not must_upload
                %}

                <tr>

                    <td>

                        <span class="sl-document-name">

                            {{ doc.label }}

                        </span>

                        <span style="color:#c63245">*</span>

                    </td>


                    <!-- SAVED EXPIRY DATE -->

                    <td>

                        {{ doc.expiry or '—' }}

                        {% if doc.available %}

                            <small style="
                                color:{{ doc.expiry_color }};
                                font-weight:650;
                            ">

                                {{ doc.expiry_status }}

                            </small>

                        {% endif %}

                    </td>


                    <!-- HR VERIFICATION STATUS -->

                    <td>

                        {% if doc.available %}

                            {{ badge(doc.status) }}

                        {% else %}

                            —

                        {% endif %}

                    </td>


                    <!-- DIRECT DOCUMENT UPLOAD -->

                    <td>

                        {% if show_renewal %}

                            <details class="sl-document-renewal">

                                <summary>

                                    Replace / Renew

                                </summary>

                        {% endif %}


                        <div class="sl-document-upload">

                            <div>

                                <label for="sl-file-{{ doc.key }}">

                                    Document Copy

                                    {% if must_upload %}*{% endif %}

                                </label>

                                <input

                                    type="file"

                                    id="sl-file-{{ doc.key }}"

                                    name="identity_file_{{ doc.key }}"

                                    accept=".pdf,.jpg,.jpeg,.png"

                                    {% if must_upload %}

                                        required

                                    {% endif %}

                                >

                                <small class="muted">

                                    PDF, JPG or PNG · Max 3 MB

                                </small>

                            </div>


                            <div>

                                <label for="sl-expiry-{{ doc.key }}">

                                    Expiry Date *

                                </label>

                                <input

                                    type="date"

                                    id="sl-expiry-{{ doc.key }}"

                                    name="identity_expiry_{{ doc.key }}"

                                    min="{{ identity_today }}"

                                    {% if must_upload %}

                                        required

                                    {% endif %}

                                >

                            </div>

                        </div>


                        {% if show_renewal %}

                            </details>

                        {% endif %}

                    </td>


                    <!-- DOWNLOAD SAVED DOCUMENT -->

                    <td>

                        {% if doc.available and not first %}

                            <a

                                class="btn btn-small btn-light"

                                href="{{ url_for(
                                    'identity_document_copy',
                                    record_id=doc.id
                                ) }}"

                            >

                                Download Copy

                            </a>

                        {% else %}

                            —

                        {% endif %}

                    </td>

                </tr>

                {% endfor %}

            </tbody>

        </table>

    </div>

    <div class="sl-document-note">

        Existing documents are retained.

        Upload a new copy only when a document is missing
        or requires replacement.

    </div>

</div>


<div class="mp-actions">

                    {% if not first %}

                        <a

                            class="btn btn-light"

                            href="{{
                                url_for('profile')
                                if own_profile
                                else url_for(
                                    'hr_employee_profile',
                                    uid=employee.id
                                )
                            }}"

                        >

                            Cancel

                        </a>

                    {% endif %}


                    <button

                        class="btn btn-purple"

                        type="submit"

                    >

                        {{ 'Save Profile & Continue'
                           if first
                           else 'Save Changes' }}

                    </button>

                </div>

            </form>

        </div>


        <script>

        (() => {

            const file = document.getElementById(
                'mp-file'
            );

            const preview = document.getElementById(
                'mp-preview'
            );

            const placeholder = document.getElementById(
                'mp-placeholder'
            );

            let previewURL = null;

            file.addEventListener('change', () => {

                file.setCustomValidity('');

                const selected = file.files[0];

                if (!selected) return;

                if (
                    !['image/jpeg','image/png']
                    .includes(selected.type)
                ) {

                    file.setCustomValidity(
                        'Select a JPG or PNG image.'
                    );

                    file.reportValidity();

                    return;

                }

                if (selected.size > 5 * 1024 * 1024) {

                    file.setCustomValidity(
                        'Maximum image size is 5 MB.'
                    );

                    file.reportValidity();

                    return;

                }

                if (previewURL) {

                    URL.revokeObjectURL(previewURL);

                }

                previewURL = URL.createObjectURL(selected);

                preview.src = previewURL;

                preview.hidden = false;

                if (placeholder) {

                    placeholder.hidden = true;

                }

            });

        })();

        </script>

        """,

        employee=employee,

        own_profile=own_profile,

        first=first,

        fields=MANAGED_PROFILE_FIELDS,

        require_complete=require_complete,

        values=values,

        errors=errors,

        photo_exists=photo_exists,

        departments=departments,

        current_identity_documents=current_identity_documents,

        identity_mandatory=identity_mandatory,

        identity_today=today(),

        identity_navigation_warning=session.pop(

            "_sl_profile_navigation_warning",

            False

        )

    )


# --- HR EMPLOYEE PROFILES LIST (app.py L15781-L16098) ---
@app.get("/hr/employee-profiles")
@admin_required
def hr_employee_profiles():

    query = request.args.get(
        "q", ""
    ).strip()[:150]

    search_value = "%" + query + "%"

    employees = rows("""

        SELECT

            id,

            name,

            email,

            employee_code,

            designation,

            department,

            project,

            status

        FROM users

        WHERE

            name LIKE ?

            OR employee_code LIKE ?

            OR department LIKE ?

            OR designation LIKE ?

            OR email LIKE ?

        ORDER BY name

    """, (

        search_value,

        search_value,

        search_value,

        search_value,

        search_value

    ))

    return page(

        "Employee Profiles",

        MANAGED_PROFILE_STYLE + """

        <div class="mp-heading">

            <div>

                <h1>Employee Profiles</h1>

                <p class="muted">

                    View and manage all employee profiles.

                    HR administrator access only.

                </p>

            </div>

            <a

                class="btn btn-purple"

                href="{{ url_for('add_employee') }}"

            >

                + Add Employee

            </a>

        </div>


        <div class="stat-grid">

            <div class="stat">

                Total Employees

                <div class="stat-number">

                    {{ total }}

                </div>

            </div>

            <div class="stat">

                Matching Profiles

                <div class="stat-number">

                    {{ employees|length }}

                </div>

            </div>

        </div>


        <div class="card">

            <h2>Employee Directory</h2>

            <form method="get" class="mp-search">

                <input

                    name="q"

                    value="{{ query }}"

                    placeholder="Search name, ID, department or email..."

                >

                <button class="btn btn-purple">

                    Search

                </button>

                <a

                    class="btn btn-light"

                    href="{{ url_for('hr_employee_profiles') }}"

                >

                    Clear

                </a>

            </form>


            <div class="table-wrap">

                <table class="mp-table">

                    <thead>

                        <tr>

                            <th>Employee Name</th>

                            <th>Employee ID</th>

                            <th>Designation</th>

                            <th>Department</th>

                            <th>Project</th>

                            <th>Status</th>

                            <th>Actions</th>

                        </tr>

                    </thead>

                    <tbody>

                        {% for employee in employees %}

                            <tr>

                                <td>

                                    <strong>

                                        {{ employee.name }}

                                    </strong>

                                    <br>

                                    <small class="muted">

                                        {{ employee.email }}

                                    </small>

                                </td>

                                <td>

                                    {{ employee.employee_code or '—' }}

                                </td>

                                <td>

                                    {{ employee.designation or '—' }}

                                </td>

                                <td>

                                    {{ employee.department or '—' }}

                                </td>

                                <td>

                                    {{ employee.project or '—' }}

                                </td>

                                <td>

                                    {{ badge(employee.status) }}

                                </td>

                                <td>

                                    <div class="inline">

                                        <a

                                            class="btn btn-small btn-light"

                                            href="{{ url_for(
                                                'hr_employee_profile',
                                                uid=employee.id
                                            ) }}"

                                        >

                                            View Profile

                                        </a>

                                        <a

                                            class="btn btn-small btn-purple"

                                            href="{{ url_for(
                                                'hr_edit_employee_profile',
                                                uid=employee.id
                                            ) }}"

                                        >

                                            Edit

                                        </a>

                                    </div>

                                </td>

                            </tr>

                        {% else %}

                            <tr>

                                <td colspan="7">

                                    No matching employees found.

                                </td>

                            </tr>

                        {% endfor %}

                    </tbody>

                </table>

            </div>

        </div>

        """,

        employees=employees,

        query=query,

        total=count(

            "SELECT COUNT(*) FROM users"

        )

    )


# --- HR EMPLOYEE PROFILE DETAIL (app.py L16105-L16317) ---
@app.get("/hr/employee-profiles/<int:uid>")
@admin_required
def hr_employee_profile(uid):

    employee = row(

        "SELECT * FROM users WHERE id=?",

        (uid,)

    )

    if not employee:

        abort(404)

    return page(

        "Employee Profile",

        MANAGED_PROFILE_STYLE + """

        <div class="mp-heading">

            <a

                class="btn btn-light"

                href="{{ url_for('hr_employee_profiles') }}"

            >

                Back to Employee Profiles

            </a>

            <a

                class="btn btn-purple"

                href="{{ url_for(
                    'hr_edit_employee_profile',
                    uid=employee.id
                ) }}"

            >

                Edit Employee Profile

            </a>

        </div>


        <div class="mp-banner">

            {% if has_photo %}

                <img

                    class="mp-photo"

                    src="{{ url_for(
                        'profile_picture',
                        uid=employee.id
                    ) }}"

                    alt="Employee photograph"

                >

            {% else %}

                <div class="mp-placeholder">

                    {{ employee.name[:1]|upper }}

                </div>

            {% endif %}

            <div>

                <h2>{{ employee.name }}</h2>

                <p>{{ employee.designation or 'Not assigned' }}</p>

                <p>{{ employee.department or 'Not assigned' }}</p>

                {{ badge(employee.status) }}

            </div>

        </div>


        <div class="card">

            <h2>Employment Information</h2>

            <div class="mp-grid">

                {% for key,label,kind,limit in fields %}

                    <div class="mp-detail">

                        <span>{{ label }}</span>

                        <strong>

                            {{ employee[key] or 'Not assigned' }}

                        </strong>

                    </div>

                {% endfor %}


                <div class="mp-detail">

                    <span>Access Role</span>

                    <strong>

                        {{ employee.role }}

                    </strong>

                </div>


                <div class="mp-detail">

                    <span>Profile Completion</span>

                    <strong>

                        {{ 'Completed'
                           if complete
                           else 'Pending' }}

                    </strong>

                </div>

            </div>

        </div>


        <div class="card">

            <h2>HR Administration</h2>

            <p class="muted">

                Configure this employee's permissions
                and approval responsibilities.

            </p>

            <div class="inline">

                <a

                    class="btn btn-purple"

                    href="{{ url_for(
                        'permissions',
                        employee=employee.id
                    ) }}"

                >

                    Manage Permissions

                </a>

                {% if employee.role == 'Employee' %}

                    <a

                        class="btn"

                        href="{{ url_for(
                            'workflow_settings',
                            uid=employee.id
                        ) }}"

                    >

                        Workflow Configuration

                    </a>

                {% endif %}

            </div>

        </div>

        """,

        employee=employee,

        fields=MANAGED_PROFILE_FIELDS,

        has_photo=managed_photo_exists(uid),

        complete=not profile_required(employee)

    )


# --- HR EDIT EMPLOYEE PROFILE (app.py L16324-L16334) ---
@app.route(

    "/hr/employee-profiles/<int:uid>/edit",

    methods=["GET", "POST"]

)
@admin_required
def hr_edit_employee_profile(uid):

    return managed_profile_editor(uid)
