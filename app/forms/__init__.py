"""
Form definitions using Flask-WTF with CSRF protection
"""
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed, FileSize
from wtforms import (
    StringField, PasswordField, TextAreaField, SelectField,
    BooleanField, IntegerField, FloatField, HiddenField, MultipleFileField
)
from wtforms.validators import (
    DataRequired, Email, Length, EqualTo, Optional,
    NumberRange, ValidationError, Regexp
)
import re


def no_html(form, field):
    """Custom validator: disallow HTML tags"""
    if field.data and re.search(r'<[^>]+>', field.data):
        raise ValidationError("HTML tags are not allowed.")


def strong_password(form, field):
    pw = field.data or ''
    errors = []
    if len(pw) < 8:
        errors.append("at least 8 characters")
    if not re.search(r'[A-Z]', pw):
        errors.append("an uppercase letter")
    if not re.search(r'[a-z]', pw):
        errors.append("a lowercase letter")
    if not re.search(r'\d', pw):
        errors.append("a digit")
    if not re.search(r'[^A-Za-z0-9]', pw):
        errors.append("a special character")
    if errors:
        raise ValidationError("Password must contain: " + ", ".join(errors))


# ─── Auth Forms ───────────────────────────────────────────────────────────────

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[
        DataRequired(), Email(message="Enter a valid email address"),
        Length(max=120)
    ])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=1, max=128)])
    remember_me = BooleanField('Keep me signed in')


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField('Current Password', validators=[DataRequired()])
    new_password = PasswordField('New Password', validators=[
        DataRequired(), Length(min=8, max=128), strong_password
    ])
    confirm_password = PasswordField('Confirm New Password', validators=[
        DataRequired(), EqualTo('new_password', message="Passwords must match")
    ])


class RequestPasswordResetForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email(), Length(max=120)])


class ResetPasswordForm(FlaskForm):
    password = PasswordField('New Password', validators=[
        DataRequired(), Length(min=8, max=128), strong_password
    ])
    confirm_password = PasswordField('Confirm Password', validators=[
        DataRequired(), EqualTo('password', message="Passwords must match")
    ])


# ─── Contact Forms ────────────────────────────────────────────────────────────

class ContactForm(FlaskForm):
    name = StringField('Full Name', validators=[
        DataRequired(), Length(min=2, max=100), no_html
    ])
    email = StringField('Email Address', validators=[
        DataRequired(), Email(), Length(max=120)
    ])
    organization = StringField('Organization', validators=[
        Optional(), Length(max=150), no_html
    ])
    phone = StringField('Phone Number', validators=[
        Optional(), Length(max=20),
        Regexp(r'^[\+\d\s\-\(\)]*$', message="Enter a valid phone number")
    ])
    inquiry_type = SelectField('Inquiry Type', choices=[
        ('general', 'General Inquiry'),
        ('partnership', 'Partnership Opportunity'),
        ('donor_collaboration', 'Donor Collaboration'),
        ('service_request', 'Service Request'),
        ('employment', 'Employment / Consultancy'),
        ('media', 'Media Inquiry'),
    ], validators=[DataRequired()])
    subject = StringField('Subject', validators=[
        DataRequired(), Length(min=3, max=200), no_html
    ])
    message = TextAreaField('Message', validators=[
        DataRequired(), Length(min=20, max=3000), no_html
    ])
    gdpr_consent = BooleanField('I consent to AquaServe processing my data to respond to this inquiry', validators=[
        DataRequired(message="You must consent to data processing")
    ])


class NewsletterForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email(), Length(max=120)])
    name = StringField('Name', validators=[Optional(), Length(max=100), no_html])


# ─── Admin Forms ─────────────────────────────────────────────────────────────

class ProjectForm(FlaskForm):
    title = StringField('Project Title', validators=[DataRequired(), Length(min=5, max=200), no_html])
    client = StringField('Client / Implementing Partner', validators=[DataRequired(), Length(max=150), no_html])
    donor = StringField('Donor', validators=[DataRequired(), Length(max=150), no_html])
    location = StringField('Location (County/Region)', validators=[DataRequired(), Length(max=200), no_html])
    country = StringField('Country', validators=[DataRequired(), Length(max=100), no_html])
    year = IntegerField('Project Year', validators=[DataRequired(), NumberRange(min=2000, max=2100)])
    sector = SelectField('Sector', choices=[
        ('Water Supply', 'Water Supply'),
        ('Sanitation', 'Sanitation'),
        ('Hygiene', 'Hygiene Promotion'),
        ('Education WASH', 'Education WASH'),
        ('Health WASH', 'Health Facility WASH'),
        ('Community WASH', 'Community WASH'),
        ('Water Security', 'Water Security'),
        ('WASH M&E', 'WASH Monitoring & Evaluation'),
        ('Capacity Building', 'Capacity Building'),
        ('Other', 'Other'),
    ], validators=[DataRequired()])
    status = SelectField('Status', choices=[
        ('completed', 'Completed'),
        ('ongoing', 'Ongoing'),
        ('pipeline', 'In Pipeline'),
    ], validators=[DataRequired()])
    problem_statement = TextAreaField('Problem Statement', validators=[DataRequired(), Length(min=50, max=2000), no_html])
    intervention = TextAreaField('Intervention Strategy', validators=[DataRequired(), Length(min=50, max=2000), no_html])
    outcomes_text = TextAreaField('Key Outcomes (one per line)', validators=[DataRequired(), Length(max=3000), no_html])
    beneficiaries = IntegerField('Number of Beneficiaries', validators=[Optional(), NumberRange(min=0)])
    budget_usd = FloatField('Budget (USD)', validators=[Optional(), NumberRange(min=0)])
    lat = FloatField('Latitude', validators=[Optional(), NumberRange(min=-90, max=90)])
    lng = FloatField('Longitude', validators=[Optional(), NumberRange(min=-180, max=180)])
    featured = BooleanField('Feature on Homepage')


class UserCreateForm(FlaskForm):
    first_name = StringField('First Name', validators=[DataRequired(), Length(min=2, max=50), no_html])
    last_name = StringField('Last Name', validators=[DataRequired(), Length(min=2, max=50), no_html])
    email = StringField('Email', validators=[DataRequired(), Email(), Length(max=120)])
    organization = StringField('Organization', validators=[Optional(), Length(max=150), no_html])
    phone = StringField('Phone', validators=[Optional(), Length(max=20)])
    role = SelectField('Role', choices=[
        ('partner', 'Partner / Donor'),
        ('project_manager', 'Project Manager'),
        ('admin', 'Admin'),
        ('super_admin', 'Super Admin'),
    ], validators=[DataRequired()])
    password = PasswordField('Temporary Password', validators=[
        DataRequired(), Length(min=8, max=128), strong_password
    ])
    assigned_projects = StringField('Assigned Project Slugs (comma-separated)', validators=[Optional()])


class ImpactMetricForm(FlaskForm):
    key = StringField('Metric Key', validators=[DataRequired(), Length(max=50)])
    value = IntegerField('Value', validators=[DataRequired(), NumberRange(min=0)])
    label = StringField('Display Label', validators=[DataRequired(), Length(max=100)])
    icon = StringField('FontAwesome Icon Class', validators=[DataRequired(), Length(max=50)])


class DocumentUploadForm(FlaskForm):
    title = StringField('Document Title', validators=[DataRequired(), Length(min=3, max=200), no_html])
    description = TextAreaField('Description', validators=[Optional(), Length(max=500), no_html])
    project_id = StringField('Associated Project ID', validators=[Optional(), Length(max=50)])
    document_type = SelectField('Document Type', choices=[
        ('report', 'Project Report'),
        ('evaluation', 'Evaluation Report'),
        ('baseline', 'Baseline Survey'),
        ('endline', 'Endline Survey'),
        ('proposal', 'Project Proposal'),
        ('budget', 'Budget Document'),
        ('contract', 'Contract / Agreement'),
        ('presentation', 'Presentation'),
        ('other', 'Other'),
    ], validators=[DataRequired()])
    access_level = SelectField('Access Level', choices=[
        ('public', 'Public'),
        ('partner', 'Partners Only'),
        ('admin', 'Admin Only'),
    ], validators=[DataRequired()])
    file = FileField('Document File', validators=[
        DataRequired(),
        FileAllowed(['pdf', 'docx', 'xlsx', 'doc', 'xls'], 'Only PDF, Word, and Excel files allowed'),
        FileSize(max_size=16 * 1024 * 1024, message="File must be under 16MB"),
    ])
