"""
Auth Blueprint - authentication, password reset, session management
"""
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_user, logout_user, login_required, current_user
from app import mongo, limiter
from app.models.user import User
from app.forms import LoginForm, ChangePasswordForm, RequestPasswordResetForm, ResetPasswordForm
from app.utils.helpers import audit_log, generate_secure_token

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute;30 per hour")
def login():
    if current_user.is_authenticated:
        return redirect(_get_redirect_for_role(current_user.role))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        user = User.get_by_email(email)

        if not user:
            # Timing-safe: hash anyway to prevent user enumeration
            from app import bcrypt
            bcrypt.check_password_hash(
                '$2b$12$EXAMPLEhashfortimingsafety1111111111111',
                form.password.data
            )
            audit_log('login_failed_unknown_user', {'email': email})
            flash('Invalid email or password.', 'danger')
            return render_template('auth/login.html', form=form)

        if not user.is_active_account:
            audit_log('login_failed_inactive', {'email': email})
            flash('Your account has been deactivated. Please contact an administrator.', 'danger')
            return render_template('auth/login.html', form=form)

        if user.is_locked:
            audit_log('login_failed_locked', {'email': email})
            flash('Account temporarily locked due to multiple failed attempts. Try again in 30 minutes.', 'danger')
            return render_template('auth/login.html', form=form)

        if not user.check_password(form.password.data):
            user.increment_failed_login()
            audit_log('login_failed_bad_password', {'email': email})
            flash('Invalid email or password.', 'danger')
            return render_template('auth/login.html', form=form)

        # Successful login
        login_user(user, remember=form.remember_me.data)
        user.update_last_login()
        audit_log('login_success')

        if user.must_change_password:
            flash('Please change your temporary password before continuing.', 'warning')
            return redirect(url_for('auth.change_password'))

        next_page = request.args.get('next')
        if next_page and next_page.startswith('/'):  # Validate redirect
            return redirect(next_page)

        return redirect(_get_redirect_for_role(user.role))

    return render_template('auth/login.html', form=form)


@auth_bp.route('/logout')
@login_required
def logout():
    audit_log('logout')
    logout_user()
    flash('You have been securely signed out.', 'info')
    return redirect(url_for('public.home'))


@auth_bp.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            audit_log('password_change_failed_bad_current')
            flash('Current password is incorrect.', 'danger')
            return render_template('auth/change_password.html', form=form)

        User.update_password(current_user._id, form.new_password.data)
        audit_log('password_changed')
        flash('Password updated successfully.', 'success')
        return redirect(_get_redirect_for_role(current_user.role))

    return render_template('auth/change_password.html', form=form)


@auth_bp.route('/forgot-password', methods=['GET', 'POST'])
@limiter.limit("5 per hour")
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for('public.home'))

    form = RequestPasswordResetForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        user = User.get_by_email(email)

        # Always show success to prevent user enumeration
        if user and user.is_active_account:
            token = generate_secure_token()
            expiry = datetime.utcnow() + timedelta(hours=2)
            mongo.db.users.update_one(
                {'email': email},
                {'$set': {'reset_token': token, 'reset_token_expiry': expiry}}
            )
            try:
                _send_reset_email(user, token)
            except Exception as e:
                current_app.logger.error(f"Reset email failed: {e}")

            audit_log('password_reset_requested', {'email': email})

        flash('If that email is registered, you will receive a password reset link shortly.', 'info')
        return redirect(url_for('auth.login'))

    return render_template('auth/forgot_password.html', form=form)


@auth_bp.route('/reset-password/<token>', methods=['GET', 'POST'])
@limiter.limit("10 per hour")
def reset_password(token):
    # Validate token
    user_doc = mongo.db.users.find_one({
        'reset_token': token,
        'reset_token_expiry': {'$gt': datetime.utcnow()}
    })
    if not user_doc:
        flash('Invalid or expired reset link. Please request a new one.', 'danger')
        return redirect(url_for('auth.forgot_password'))

    user = User(user_doc)
    form = ResetPasswordForm()

    if form.validate_on_submit():
        User.update_password(user._id, form.password.data)
        audit_log('password_reset_completed')
        flash('Password reset successful. Please log in with your new password.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/reset_password.html', form=form, token=token)


def _get_redirect_for_role(role):
    mapping = {
        'super_admin': 'admin.dashboard',
        'admin': 'admin.dashboard',
        'project_manager': 'portal.dashboard',
        'partner': 'portal.dashboard',
    }
    return url_for(mapping.get(role, 'portal.dashboard'))


def _send_reset_email(user, token):
    from flask_mail import Message
    from app import mail
    reset_url = url_for('auth.reset_password', token=token, _external=True)
    msg = Message(
        subject="Password Reset Request - AquaServe Consulting Ltd",
        recipients=[user.email],
        html=f"""
        <h2>Password Reset Request</h2>
        <p>Hello {user.first_name},</p>
        <p>We received a request to reset your AquaServe Portal password.</p>
        <p><a href="{reset_url}" style="background:#0e7490;color:white;padding:10px 20px;text-decoration:none;border-radius:4px;">Reset Password</a></p>
        <p>This link expires in 2 hours. If you did not request this, please ignore this email.</p>
        <p>AquaServe Consulting Ltd | Nairobi, Kenya</p>
        """
    )
    mail.send(msg)
