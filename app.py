import os
import uuid
import secrets
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
load_dotenv()
from flask_wtf.csrf import CSRFProtect

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    send_from_directory,
    abort
)

from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    logout_user,
    login_required,
    current_user
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from werkzeug.utils import secure_filename


# -------------------------
# APPLICATION CONFIGURATION
# -------------------------

app = Flask(__name__)



UPLOAD_FOLDER = os.path.join(app.instance_path, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

# Temporary development secret. Replace before deployment.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")

if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY is missing. Check your .env file.")

csrf = CSRFProtect(app)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///users.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


# -------------------------
# LOGIN CONFIGURATION
# -------------------------

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


# -------------------------
# DATABASE MODELS
# -------------------------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class File(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), unique=True, nullable=False)

    upload_date = db.Column(
        db.DateTime,
        server_default=db.func.now(),
        nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    owner = db.relationship("User", backref="files")


class ShareLink(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    token = db.Column(
        db.String(64),
        unique=True,
        nullable=False
    )

    file_id = db.Column(
        db.Integer,
        db.ForeignKey("file.id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.now(),
        nullable=False
    )

    expires_at = db.Column(
        db.DateTime,
        nullable=False
    )

    is_active = db.Column(
        db.Boolean,
        default=True,
        nullable=False
    )

    shared_file = db.relationship("File", backref="share_links")


# -------------------------
# USER LOADER
# -------------------------

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# -------------------------
# HOME PAGE
# -------------------------

@app.route("/")
def home():
    return render_template("index.html")


# -------------------------
# USER REGISTRATION
# -------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or not password:
            flash("All fields are required.")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return redirect(url_for("register"))

        existing_user = User.query.filter(
            (User.username == username) |
            (User.email == email)
        ).first()

        if existing_user:
            flash("Username or email already exists.")
            return redirect(url_for("register"))

        new_user = User(
            username=username,
            email=email
        )

        new_user.set_password(password)

        db.session.add(new_user)
        db.session.commit()

        flash("Registration successful! You can now log in.")
        return redirect(url_for("login"))

    return render_template("register.html")


# -------------------------
# USER LOGIN
# -------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):

            login_user(user)

            flash("Login successful!")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.")
        return redirect(url_for("login"))

    return render_template("login.html")


# -------------------------
# USER LOGOUT
# -------------------------

@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    flash("You have been logged out.")

    return redirect(url_for("home"))


# -------------------------
# USER DASHBOARD
# -------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    files = File.query.filter_by(
        user_id=current_user.id
    ).order_by(File.upload_date.desc()).all()

    return render_template(
        "dashboard.html",
        user=current_user,
        files=files
    )


# -------------------------
# FILE UPLOAD
# -------------------------


@app.route("/upload", methods=["POST"])
@login_required
def upload_file():

    if "file" not in request.files:
        flash("No file selected.")
        return redirect(url_for("dashboard"))

    # Get the uploaded file first
    uploaded_file = request.files["file"]

    # Check whether a filename was provided
    if uploaded_file.filename == "":
        flash("Please select a file.")
        return redirect(url_for("dashboard"))

    # Check file size when content length is available
    if uploaded_file.content_length is not None:
        if uploaded_file.content_length > 10 * 1024 * 1024:
            flash("File size must not exceed 10 MB.")
            return redirect(url_for("dashboard"))

    # Allowed extensions
    allowed_extensions = {
        "pdf", "png", "jpg", "jpeg",
        "txt", "docx", "xlsx"
    }

    # Sanitize original filename
    original_filename = secure_filename(uploaded_file.filename)

    if not original_filename or "." not in original_filename:
        flash("Invalid filename.")
        return redirect(url_for("dashboard"))

    extension = original_filename.rsplit(".", 1)[1].lower()

    if extension not in allowed_extensions:
        flash("This file type is not allowed.")
        return redirect(url_for("dashboard"))

    # Generate a random storage filename
    stored_filename = f"{uuid.uuid4().hex}.{extension}"

    file_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        stored_filename
    )

    uploaded_file.save(file_path)

    # Save file information in database
    new_file = File(
        original_filename=original_filename,
        stored_filename=stored_filename,
        user_id=current_user.id
    )

    db.session.add(new_file)

    try:
        db.session.commit()
    except Exception:
        db.session.rollback()

        if os.path.exists(file_path):
            os.remove(file_path)

        raise

    flash("File uploaded successfully!")

    return redirect(url_for("dashboard"))


# -------------------------
# FILE DOWNLOAD (OWNER ONLY)
# -------------------------

@app.route("/download/<int:file_id>")
@login_required
def download_file(file_id):

    file = File.query.filter_by(
        id=file_id,
        user_id=current_user.id
    ).first_or_404()

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        file.stored_filename,
        as_attachment=True,
        download_name=file.original_filename
    )


# -------------------------
# MULTIPLE FILE DELETION
# -------------------------

@app.route("/delete-selected", methods=["POST"])
@login_required
def delete_selected_files():

    selected_ids = request.form.getlist("file_ids")

    if not selected_ids:
        flash("Please select at least one file.")
        return redirect(url_for("dashboard"))

    # Validate submitted IDs
    try:
        selected_ids = [int(file_id) for file_id in selected_ids]
    except ValueError:
        abort(400)

    files = File.query.filter(
        File.id.in_(selected_ids),
        File.user_id == current_user.id
    ).all()

    if not files:
        flash("No valid files selected.")
        return redirect(url_for("dashboard"))

    for file in files:

        # Remove associated sharing links
        ShareLink.query.filter_by(file_id=file.id).delete()

        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            file.stored_filename
        )

        if os.path.exists(file_path):
            os.remove(file_path)

        db.session.delete(file)

    db.session.commit()

    flash(f"{len(files)} file(s) deleted successfully!")

    return redirect(url_for("dashboard"))


# -------------------------
# CREATE SECURE SHARING LINK
# -------------------------

@app.route("/create-share/<int:file_id>", methods=["POST"])
@login_required
def create_share_link(file_id):

    file = File.query.filter_by(
        id=file_id,
        user_id=current_user.id
    ).first_or_404()

    token = secrets.token_urlsafe(32)

    expiry_time = datetime.utcnow() + timedelta(hours=24)

    new_share_link = ShareLink(
        token=token,
        file_id=file.id,
        expires_at=expiry_time,
        is_active=True
    )

    db.session.add(new_share_link)
    db.session.commit()

    share_url = url_for(
        "shared_download",
        token=token,
        _external=True
    )

    flash(f"Your sharing link: {share_url}")

    return redirect(url_for("dashboard"))


# -------------------------
# PUBLIC SHARED FILE DOWNLOAD
# -------------------------

@app.route("/shared/<token>")
def shared_download(token):

    share_link = ShareLink.query.filter_by(
        token=token,
        is_active=True
    ).first_or_404()

    if share_link.expires_at <= datetime.utcnow():
        abort(410, description="This sharing link has expired.")

    shared_file = share_link.shared_file

    if shared_file is None:
        abort(404)

    file_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        shared_file.stored_filename
    )

    if not os.path.exists(file_path):
        abort(404)

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        shared_file.stored_filename,
        as_attachment=True,
        download_name=shared_file.original_filename
    )
@app.route("/revoke-share/<int:share_id>", methods=["POST"])
@login_required
def revoke_share_link(share_id):

    share_link = ShareLink.query.join(File).filter(
        ShareLink.id == share_id,
        File.user_id == current_user.id
    ).first_or_404()

    share_link.is_active = False

    db.session.commit()

    flash("Sharing link revoked successfully!")

    return redirect(url_for("dashboard"))


# -------------------------
# CREATE DATABASE TABLES
# -------------------------

if __name__ == "__main__":

    with app.app_context():
        db.create_all()

    app.run(debug=False)