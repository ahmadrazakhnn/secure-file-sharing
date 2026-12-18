
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os
import tempfile
import pytest
from io import BytesIO
from datetime import datetime, timedelta

from app import app, db, User, File, ShareLink


# ----------------------------------
# TEST DATABASE AND CLIENT FIXTURE
# ----------------------------------

@pytest.fixture
def client():
    test_dir = tempfile.mkdtemp()

    app.config.update({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": (
            "sqlite:///" + os.path.join(test_dir, "test.db")
        ),
        "UPLOAD_FOLDER": os.path.join(test_dir, "uploads"),
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret-key"
    })

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    with app.app_context():
        db.create_all()

        yield app.test_client()

        db.session.remove()
        db.drop_all()


# ----------------------------------
# HELPER FUNCTIONS
# ----------------------------------

def register_user(client, username="testuser",
                  email="test@example.com",
                  password="password123"):

    return client.post("/register", data={
        "username": username,
        "email": email,
        "password": password
    }, follow_redirects=True)


def login_user(client, email="test@example.com",
               password="password123"):

    return client.post("/login", data={
        "email": email,
        "password": password
    }, follow_redirects=True)


def create_test_file(client):
    return client.post(
        "/upload",
        data={
            "file": (
                BytesIO(b"This is a test file"),
                "test.txt"
            )
        },
        content_type="multipart/form-data",
        follow_redirects=True
    )


# ----------------------------------
# HOME PAGE TEST
# ----------------------------------

def test_home_page(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"html" in response.data.lower()


# ----------------------------------
# REGISTRATION TESTS
# ----------------------------------

def test_user_registration(client):
    response = register_user(client)

    assert response.status_code == 200
    assert b"Registration successful" in response.data

    user = User.query.filter_by(
        email="test@example.com"
    ).first()

    assert user is not None
    assert user.password_hash != "password123"
    assert user.check_password("password123")


def test_duplicate_registration(client):
    register_user(client)

    response = register_user(client)

    assert response.status_code == 200
    assert b"already exists" in response.data


def test_short_password_registration(client):
    response = register_user(
        client,
        username="shortuser",
        email="short@example.com",
        password="123"
    )

    assert response.status_code == 200
    assert b"at least 8 characters" in response.data


# ----------------------------------
# LOGIN TESTS
# ----------------------------------

def test_user_login(client):
    register_user(client)

    response = login_user(client)

    assert response.status_code == 200
    assert b"Login successful" in response.data


def test_login_with_wrong_password(client):
    register_user(client)

    response = login_user(
        client,
        password="incorrect123"
    )

    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


def test_login_with_unknown_email(client):
    response = login_user(
        client,
        email="unknown@example.com"
    )

    assert response.status_code == 200
    assert b"Invalid email or password" in response.data


# ----------------------------------
# AUTHENTICATION TESTS
# ----------------------------------

def test_dashboard_requires_login(client):
    response = client.get("/dashboard")

    assert response.status_code == 302
    assert "/login" in response.location


def test_logout_requires_login(client):
    response = client.post("/logout")

    assert response.status_code == 302
    assert "/login" in response.location


def test_user_can_logout(client):
    register_user(client)
    login_user(client)

    response = client.post("/logout")

    assert response.status_code == 302
    assert response.location.endswith("/")

    dashboard_response = client.get("/dashboard")

    assert dashboard_response.status_code == 302
    assert "/login" in dashboard_response.location


# ----------------------------------
# FILE UPLOAD TESTS
# ----------------------------------

def test_file_upload(client):
    register_user(client)
    login_user(client)

    response = create_test_file(client)

    assert response.status_code == 200
    assert b"File uploaded successfully" in response.data

    uploaded_file = File.query.first()

    assert uploaded_file is not None
    assert uploaded_file.original_filename == "test.txt"


def test_upload_without_login(client):
    response = client.post(
        "/upload",
        data={
            "file": (
                BytesIO(b"This is a test file"),
                "test.txt"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 302
    assert "/login" in response.location


def test_upload_rejects_unsupported_extension(client):
    register_user(client)
    login_user(client)

    response = client.post(
        "/upload",
        data={
            "file": (
                BytesIO(b"not allowed"),
                "malware.exe"
            )
        },
        content_type="multipart/form-data",
        follow_redirects=True
    )

    assert response.status_code == 200
    assert b"not allowed" in response.data.lower()


# ----------------------------------
# FILE DOWNLOAD TESTS
# ----------------------------------

def test_file_download(client):
    register_user(client)
    login_user(client)
    create_test_file(client)

    uploaded_file = File.query.first()

    response = client.get(
        f"/download/{uploaded_file.id}"
    )

    assert response.status_code == 200
    assert response.data == b"This is a test file"


def test_download_requires_login(client):
    register_user(client)
    login_user(client)
    create_test_file(client)

    uploaded_file = File.query.first()

    client.post("/logout")

    response = client.get(
        f"/download/{uploaded_file.id}"
    )

    assert response.status_code == 302


# ----------------------------------
# FILE OWNERSHIP TESTS
# ----------------------------------

def test_user_cannot_download_another_users_file(client):
    register_user(client, "userone", "one@example.com")
    login_user(client, "one@example.com")
    create_test_file(client)

    uploaded_file = File.query.first()

    client.post("/logout")

    register_user(client, "usertwo", "two@example.com")
    login_user(client, "two@example.com")

    response = client.get(
        f"/download/{uploaded_file.id}"
    )

    assert response.status_code == 404


# ----------------------------------
# SECURE SHARING TESTS
# ----------------------------------

def test_create_share_link(client):
    register_user(client)
    login_user(client)
    create_test_file(client)

    uploaded_file = File.query.first()

    response = client.post(
        f"/create-share/{uploaded_file.id}",
        follow_redirects=True
    )

    assert response.status_code == 200

    share_link = ShareLink.query.filter_by(
        file_id=uploaded_file.id
    ).first()

    assert share_link is not None
    assert share_link.is_active is True


def test_public_shared_download(client):
    register_user(client)
    login_user(client)
    create_test_file(client)

    uploaded_file = File.query.first()

    client.post(f"/create-share/{uploaded_file.id}")

    share_link = ShareLink.query.filter_by(
        file_id=uploaded_file.id
    ).first()

    response = client.get(
        f"/shared/{share_link.token}"
    )

    assert response.status_code == 200
    assert response.data == b"This is a test file"


def test_expired_share_link(client):
    register_user(client)
    login_user(client)
    create_test_file(client)

    uploaded_file = File.query.first()

    expired_link = ShareLink(
        token="expired-test-token",
        file_id=uploaded_file.id,
        expires_at=datetime.utcnow() - timedelta(hours=1),
        is_active=True
    )

    db.session.add(expired_link)
    db.session.commit()

    response = client.get(
        f"/shared/{expired_link.token}"
    )

    assert response.status_code == 410


def test_inactive_share_link(client):
    register_user(client)
    login_user(client)
    create_test_file(client)

    uploaded_file = File.query.first()

    inactive_link = ShareLink(
        token="inactive-test-token",
        file_id=uploaded_file.id,
        expires_at=datetime.utcnow() + timedelta(hours=24),
        is_active=False
    )

    db.session.add(inactive_link)
    db.session.commit()

    response = client.get(
        f"/shared/{inactive_link.token}"
    )

    assert response.status_code == 404


# ----------------------------------
# DATABASE MODEL TEST
# ----------------------------------

def test_password_hashing(client):
    user = User(
        username="hashuser",
        email="hash@example.com"
    )

    user.set_password("securepassword123")

    assert user.password_hash != "securepassword123"
    assert user.check_password("securepassword123")
    assert not user.check_password("wrongpassword")
