"""
Utility functions - file handling, audit logging, email, security helpers
"""
import os
import re
import uuid
import secrets
import hashlib
import logging
from datetime import datetime
from functools import wraps
from flask import current_app, abort, request
from flask_login import current_user
from werkzeug.utils import secure_filename
from app import mongo

logger = logging.getLogger(__name__)


# ─── Role-based decorators ───────────────────────────────────────────────────

def role_required(*roles):
    """Decorator: require specific roles to access a route"""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                audit_log('unauthorized_access', {
                    'endpoint': request.endpoint,
                    'required_roles': list(roles),
                    'user_role': current_user.role,
                })
                abort(403)
            return f(*args, **kwargs)
        return decorated
    return decorator


def admin_required(f):
    return role_required('super_admin', 'admin')(f)


def super_admin_required(f):
    return role_required('super_admin')(f)


# ─── File handling ────────────────────────────────────────────────────────────

def allowed_file(filename, is_image=False):
    if '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    if is_image:
        return ext in current_app.config.get('ALLOWED_IMAGE_EXTENSIONS', set())
    return ext in current_app.config.get('ALLOWED_EXTENSIONS', set())


def save_uploaded_file(file_obj, subfolder='documents', is_image=False):
    """
    Securely save an uploaded file.
    Returns (saved_filename, file_path) or raises ValueError.
    """
    if not file_obj or not file_obj.filename:
        raise ValueError("No file provided")

    filename = secure_filename(file_obj.filename)
    if not filename or not allowed_file(filename, is_image=is_image):
        raise ValueError("Invalid file type")

    # Check file size
    file_obj.seek(0, 2)
    size = file_obj.tell()
    file_obj.seek(0)
    max_size = current_app.config.get('MAX_CONTENT_LENGTH', 16 * 1024 * 1024)
    if size > max_size:
        raise ValueError(f"File too large. Maximum size is {max_size // (1024*1024)}MB")

    # Generate unique name to prevent collisions / path traversal
    ext = filename.rsplit('.', 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex}.{ext}"

    upload_base = current_app.config.get('UPLOAD_FOLDER', 'uploads')
    upload_dir = os.path.join(upload_base, subfolder)
    os.makedirs(upload_dir, exist_ok=True)

    save_path = os.path.join(upload_dir, unique_name)
    file_obj.save(save_path)

    # Compute SHA256 for integrity
    sha256 = _file_sha256(save_path)

    return unique_name, save_path, sha256


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            h.update(chunk)
    return h.hexdigest()


# ─── Audit logging ────────────────────────────────────────────────────────────

def audit_log(action, metadata=None):
    """Write an audit log entry to MongoDB"""
    try:
        entry = {
            'action': action,
            'user_id': str(current_user._id) if current_user.is_authenticated else None,
            'user_email': current_user.email if current_user.is_authenticated else None,
            'ip_address': _get_real_ip(),
            'user_agent': request.headers.get('User-Agent', '')[:500],
            'endpoint': request.endpoint,
            'timestamp': datetime.utcnow(),
            'metadata': metadata or {},
        }
        mongo.db.audit_logs.insert_one(entry)
    except Exception as e:
        logger.error(f"Audit log failed: {e}")


def _get_real_ip():
    """Get real IP, respecting reverse proxy"""
    if request.headers.get('X-Forwarded-For'):
        return request.headers['X-Forwarded-For'].split(',')[0].strip()
    return request.remote_addr


# ─── Token generation ─────────────────────────────────────────────────────────

def generate_secure_token():
    return secrets.token_urlsafe(32)


# ─── Input sanitization ───────────────────────────────────────────────────────

def sanitize_text(text, max_length=1000):
    """Strip dangerous characters, limit length"""
    if not text:
        return ''
    # Remove potential XSS vectors
    text = re.sub(r'<[^>]+>', '', str(text))
    text = text.strip()
    return text[:max_length]


def slugify(text):
    """Convert text to URL-safe slug"""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_-]+', '-', text)
    text = re.sub(r'^-+|-+$', '', text)
    return text


# ─── Pagination helper ────────────────────────────────────────────────────────

def paginate(query_cursor, page, per_page):
    """Simple MongoDB pagination wrapper"""
    total = query_cursor.count()
    items = list(query_cursor.skip((page - 1) * per_page).limit(per_page))
    total_pages = (total + per_page - 1) // per_page
    return {
        'items': items,
        'page': page,
        'per_page': per_page,
        'total': total,
        'total_pages': total_pages,
        'has_prev': page > 1,
        'has_next': page < total_pages,
    }


# ─── Email helpers ────────────────────────────────────────────────────────────

def send_contact_notification(submission):
    """Send contact form notification email"""
    try:
        from flask_mail import Message
        from app import mail
        msg = Message(
            subject=f"[AquaServe] New Contact: {submission.get('subject', 'General Inquiry')}",
            recipients=[current_app.config['MAIL_CONTACT_RECIPIENT']],
            html=_build_contact_email(submission),
        )
        mail.send(msg)
    except Exception as e:
        logger.error(f"Email send failed: {e}")


def _build_contact_email(s):
    return f"""
    <h2>New Contact Form Submission</h2>
    <table>
        <tr><td><b>Name:</b></td><td>{s.get('name', '')}</td></tr>
        <tr><td><b>Email:</b></td><td>{s.get('email', '')}</td></tr>
        <tr><td><b>Organization:</b></td><td>{s.get('organization', '')}</td></tr>
        <tr><td><b>Type:</b></td><td>{s.get('inquiry_type', '')}</td></tr>
        <tr><td><b>Message:</b></td><td>{s.get('message', '')}</td></tr>
        <tr><td><b>Submitted:</b></td><td>{s.get('created_at', '')}</td></tr>
    </table>
    """
