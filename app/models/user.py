"""
User Model - MongoDB-backed with Flask-Login
"""
from datetime import datetime
from bson import ObjectId
from flask_login import UserMixin
from app import mongo, bcrypt


class User(UserMixin):
    """User model backed by MongoDB"""

    ROLES = ['super_admin', 'admin', 'project_manager', 'partner']

    def __init__(self, user_doc):
        self._id = user_doc.get('_id')
        self.email = user_doc.get('email', '').lower()
        self.first_name = user_doc.get('first_name', '')
        self.last_name = user_doc.get('last_name', '')
        self.role = user_doc.get('role', 'partner')
        self.is_active_account = user_doc.get('is_active', True)
        self.organization = user_doc.get('organization', '')
        self.phone = user_doc.get('phone', '')
        self.avatar = user_doc.get('avatar', '')
        self.created_at = user_doc.get('created_at', datetime.utcnow())
        self.last_login = user_doc.get('last_login')
        self.password_hash = user_doc.get('password_hash', '')
        self.must_change_password = user_doc.get('must_change_password', False)
        self.failed_logins = user_doc.get('failed_logins', 0)
        self.locked_until = user_doc.get('locked_until')
        self.email_verified = user_doc.get('email_verified', False)
        self.reset_token = user_doc.get('reset_token')
        self.reset_token_expiry = user_doc.get('reset_token_expiry')
        self.assigned_projects = user_doc.get('assigned_projects', [])

    def get_id(self):
        return str(self._id)

    @property
    def is_active(self):
        return self.is_active_account

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def is_super_admin(self):
        return self.role == 'super_admin'

    @property
    def is_admin(self):
        return self.role in ['super_admin', 'admin']

    @property
    def is_project_manager(self):
        return self.role in ['super_admin', 'admin', 'project_manager']

    @property
    def is_locked(self):
        if self.locked_until and self.locked_until > datetime.utcnow():
            return True
        return False

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

    def update_last_login(self):
        mongo.db.users.update_one(
            {'_id': self._id},
            {'$set': {'last_login': datetime.utcnow(), 'failed_logins': 0, 'locked_until': None}}
        )

    def increment_failed_login(self):
        from datetime import timedelta
        new_count = self.failed_logins + 1
        update = {'$set': {'failed_logins': new_count}}
        if new_count >= 5:
            update['$set']['locked_until'] = datetime.utcnow() + timedelta(minutes=30)
        mongo.db.users.update_one({'_id': self._id}, update)

    @staticmethod
    def get_by_id(user_id):
        try:
            doc = mongo.db.users.find_one({'_id': ObjectId(user_id)})
            return User(doc) if doc else None
        except Exception:
            return None

    @staticmethod
    def get_by_email(email):
        doc = mongo.db.users.find_one({'email': email.lower().strip()})
        return User(doc) if doc else None

    @staticmethod
    def create(email, password, first_name, last_name, role='partner', organization='', phone=''):
        """Create new user - returns user or raises ValueError"""
        if role not in User.ROLES:
            raise ValueError(f"Invalid role: {role}")
        if User.get_by_email(email):
            raise ValueError("Email already registered")

        password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
        doc = {
            'email': email.lower().strip(),
            'password_hash': password_hash,
            'first_name': first_name.strip(),
            'last_name': last_name.strip(),
            'role': role,
            'organization': organization.strip(),
            'phone': phone.strip(),
            'is_active': True,
            'email_verified': False,
            'must_change_password': False,
            'failed_logins': 0,
            'locked_until': None,
            'created_at': datetime.utcnow(),
            'last_login': None,
            'assigned_projects': [],
            'avatar': '',
            'reset_token': None,
            'reset_token_expiry': None,
        }
        result = mongo.db.users.insert_one(doc)
        doc['_id'] = result.inserted_id
        return User(doc)

    @staticmethod
    def update_password(user_id, new_password):
        pw_hash = bcrypt.generate_password_hash(new_password).decode('utf-8')
        mongo.db.users.update_one(
            {'_id': ObjectId(user_id)},
            {'$set': {'password_hash': pw_hash, 'must_change_password': False, 'reset_token': None, 'reset_token_expiry': None}}
        )

    def to_dict(self):
        return {
            'id': str(self._id),
            'email': self.email,
            'full_name': self.full_name,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'role': self.role,
            'organization': self.organization,
            'phone': self.phone,
            'is_active': self.is_active_account,
            'email_verified': self.email_verified,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None,
        }
