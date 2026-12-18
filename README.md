
# 🔐 Secure File Sharing Platform

A web-based secure file-sharing application built using Python Flask. Users can register, log in, upload files, download files, and share files through secure links.

## Features

- User registration and login
- Password-protected accounts
- Secure file uploads and downloads
- File ownership protection
- File sharing through unique links
- Sharing links expire after 24 hours
- Revoke sharing links
- Multiple file deletion
- CSRF protection
- File extension validation
- Maximum upload size of 10 MB
- Responsive dashboard

## Technologies Used

- Python
- Flask
- Flask-SQLAlchemy
- SQLite
- Flask-Login
- Flask-WTF
- HTML
- CSS

## Project Structure

```text
secure-file-sharing/
├── app.py
├── README.md
├── requirements.txt
├── instance/
│   ├── users.db
│   └── uploads/
├── static/
└── templates/
    ├── dashboard.html
    ├── index.html
    ├── login.html
    └── register.html
```

## Installation

### 1. Clone or download the project

### 2. Create a virtual environment

```bash
python3 -m venv venv
```

### 3. Activate the environment

```bash
source venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure environment variables

Create a `.env` file and add a strong random SECRET_KEY.

### 6. Run the application

```bash
python app.py
```

Open your browser:

http://127.0.0.1:5000

## Security Features

- Environment-based secret key configuration
- CSRF protection
- User-specific file access
- Secure filename handling
- Unique stored filenames
- File extension restrictions
- Upload size restrictions
- Expiring sharing links

## Future Improvements

- Stronger file-content validation
- Password reset functionality
- Improved file management
- Deployment to a production server

## Author

Developed as a Secure File Sharing Platform project.
