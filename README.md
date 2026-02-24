# AquaServe Consulting Ltd — Corporate Website & Partner Portal

Production-grade Flask web platform for a WASH consultancy.

## Tech Stack
- **Backend**: Python Flask (Blueprints, Flask-Login, Flask-WTF, Flask-Mail, Flask-Limiter, Flask-Talisman)
- **Database**: MongoDB (via Flask-PyMongo)
- **Frontend**: Bootstrap 5, Fraunces + DM Sans fonts, Chart.js, Leaflet.js
- **Security**: bcrypt, CSRF, CSP headers, rate limiting, RBAC, audit logging

## Quick Start

```bash
# 1. Clone & setup environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env with your values

# 3. Start MongoDB
mongod --dbpath ./data

# 4. Run development server
python run.py
```

Visit http://localhost:5000

## Architecture
```
aquaserve/
├── app/
│   ├── __init__.py          # App factory, extension init, DB seed
│   ├── blueprints/
│   │   ├── public/          # Public website (home, services, projects, impact, contact)
│   │   ├── auth/            # Login, logout, password reset
│   │   ├── portal/          # Secure partner document portal
│   │   └── admin/           # CMS admin dashboard
│   ├── models/user.py       # User model (Flask-Login)
│   ├── forms/__init__.py    # All WTForms with CSRF
│   ├── utils/helpers.py     # File handling, audit logging, sanitization
│   ├── static/css/main.css  # Full design system
│   └── templates/           # Jinja2 templates (all pages)
├── config/settings.py       # Dev/Test/Prod configs
├── run.py                   # WSGI entry point
├── requirements.txt
├── nginx.conf               # Production Nginx config
└── .env.example
```

## Security Features
- bcrypt password hashing (12 rounds production)
- CSRF protection on all forms
- Content Security Policy via Flask-Talisman
- Rate limiting (login: 10/min, contact: 10/hr)
- Role-Based Access Control (super_admin, admin, project_manager, partner)
- Account lockout after 5 failed logins (30 min)
- Secure file uploads (UUID rename, type + size validation, SHA256 integrity)
- Files served through auth check (not directly accessible)
- Comprehensive audit logging
- XSS prevention via input sanitization
- Session security (HttpOnly, SameSite)
- Timing-safe login to prevent user enumeration

## Roles
| Role | Access |
|------|--------|
| super_admin | Full system access, can delete, manage all |
| admin | CMS access, manage users, projects, documents |
| project_manager | Upload documents, view assigned projects |
| partner | View/download accessible documents |

## Production Deployment
```bash
# Install & run with Gunicorn
pip install gunicorn
gunicorn -w 4 -b 127.0.0.1:8000 "run:application"

# Set production environment
export FLASK_ENV=production
export SECRET_KEY=<long-random-key>
export MONGO_URI=mongodb+srv://...
```

Use the provided nginx.conf with Let's Encrypt SSL.

## MongoDB Collections
`users`, `projects`, `services`, `documents`, `partners`, `insights`, `jobs`, `impact_metrics`, `contact_submissions`, `newsletter`, `audit_logs`, `team`
