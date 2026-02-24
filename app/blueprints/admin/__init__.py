"""
Admin Blueprint - CMS, user management, content management
"""
import os
from datetime import datetime
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, abort, jsonify, current_app)
from flask_login import login_required, current_user
from bson import ObjectId
from app import mongo
from app.forms import ProjectForm, UserCreateForm, ImpactMetricForm, DocumentUploadForm
from app.models.user import User
from app.utils.helpers import (audit_log, admin_required, super_admin_required,
                                sanitize_text, slugify, save_uploaded_file)

admin_bp = Blueprint('admin', __name__)


def admin_context():
    """Common admin stats for sidebar"""
    return {
        'total_projects': mongo.db.projects.count_documents({}),
        'total_users': mongo.db.users.count_documents({}),
        'total_docs': mongo.db.documents.count_documents({}),
        'new_contacts': mongo.db.contact_submissions.count_documents({'status': 'new'}),
        'newsletter_count': mongo.db.newsletter.count_documents({'active': True}),
    }


# ─── Dashboard ────────────────────────────────────────────────────────────────

@admin_bp.route('/')
@login_required
@admin_required
def dashboard():
    stats = admin_context()

    # Recent activity
    recent_logs = list(mongo.db.audit_logs.find().sort('timestamp', -1).limit(20))
    recent_contacts = list(mongo.db.contact_submissions.find({'status': 'new'}).sort('created_at', -1).limit(5))

    # Beneficiaries by year pipeline
    pipeline = [
        {'$group': {'_id': '$year', 'beneficiaries': {'$sum': '$beneficiaries'}, 'projects': {'$sum': 1}}},
        {'$sort': {'_id': 1}}
    ]
    yearly = list(mongo.db.projects.aggregate(pipeline))

    return render_template('admin/dashboard.html',
                           stats=stats,
                           recent_logs=recent_logs,
                           recent_contacts=recent_contacts,
                           yearly_stats=yearly,
                           ctx=admin_context())


# ─── Projects CRUD ────────────────────────────────────────────────────────────

@admin_bp.route('/projects')
@login_required
@admin_required
def projects():
    items = list(mongo.db.projects.find().sort('year', -1))
    return render_template('admin/projects.html', projects=items, ctx=admin_context())


@admin_bp.route('/projects/new', methods=['GET', 'POST'])
@login_required
@admin_required
def project_new():
    form = ProjectForm()
    if form.validate_on_submit():
        outcomes = [o.strip() for o in (form.outcomes_text.data or '').split('\n') if o.strip()]
        base_slug = slugify(form.title.data)
        slug = _unique_slug(base_slug, 'projects')

        project = {
            'title': form.title.data.strip(),
            'slug': slug,
            'client': sanitize_text(form.client.data),
            'donor': sanitize_text(form.donor.data),
            'location': sanitize_text(form.location.data),
            'country': sanitize_text(form.country.data),
            'year': form.year.data,
            'sector': form.sector.data,
            'status': form.status.data,
            'problem_statement': sanitize_text(form.problem_statement.data, 2000),
            'intervention': sanitize_text(form.intervention.data, 2000),
            'outcomes': outcomes,
            'beneficiaries': form.beneficiaries.data or 0,
            'budget_usd': form.budget_usd.data or 0,
            'lat': form.lat.data,
            'lng': form.lng.data,
            'featured': form.featured.data,
            'created_at': datetime.utcnow(),
            'created_by': str(current_user._id),
        }
        mongo.db.projects.insert_one(project)
        audit_log('project_created', {'slug': slug})
        flash('Project created successfully.', 'success')
        return redirect(url_for('admin.projects'))

    return render_template('admin/project_form.html', form=form, action='Create', ctx=admin_context())


@admin_bp.route('/projects/<project_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def project_edit(project_id):
    try:
        project = mongo.db.projects.find_one({'_id': ObjectId(project_id)})
    except Exception:
        abort(404)
    if not project:
        abort(404)

    form = ProjectForm(data={
        **project,
        'outcomes_text': '\n'.join(project.get('outcomes', [])),
    })

    if form.validate_on_submit():
        outcomes = [o.strip() for o in (form.outcomes_text.data or '').split('\n') if o.strip()]
        update = {
            'title': form.title.data.strip(),
            'client': sanitize_text(form.client.data),
            'donor': sanitize_text(form.donor.data),
            'location': sanitize_text(form.location.data),
            'country': sanitize_text(form.country.data),
            'year': form.year.data,
            'sector': form.sector.data,
            'status': form.status.data,
            'problem_statement': sanitize_text(form.problem_statement.data, 2000),
            'intervention': sanitize_text(form.intervention.data, 2000),
            'outcomes': outcomes,
            'beneficiaries': form.beneficiaries.data or 0,
            'budget_usd': form.budget_usd.data or 0,
            'lat': form.lat.data,
            'lng': form.lng.data,
            'featured': form.featured.data,
            'updated_at': datetime.utcnow(),
            'updated_by': str(current_user._id),
        }
        mongo.db.projects.update_one({'_id': ObjectId(project_id)}, {'$set': update})
        audit_log('project_updated', {'project_id': project_id})
        flash('Project updated.', 'success')
        return redirect(url_for('admin.projects'))

    return render_template('admin/project_form.html', form=form, project=project,
                           action='Edit', ctx=admin_context())


@admin_bp.route('/projects/<project_id>/delete', methods=['POST'])
@login_required
@super_admin_required
def project_delete(project_id):
    try:
        result = mongo.db.projects.delete_one({'_id': ObjectId(project_id)})
        if result.deleted_count:
            audit_log('project_deleted', {'project_id': project_id})
            flash('Project deleted.', 'success')
        else:
            flash('Project not found.', 'warning')
    except Exception:
        flash('Error deleting project.', 'danger')
    return redirect(url_for('admin.projects'))


# ─── Users management ────────────────────────────────────────────────────────

@admin_bp.route('/users')
@login_required
@admin_required
def users():
    all_users = list(mongo.db.users.find().sort('created_at', -1))
    return render_template('admin/users.html', users=all_users, ctx=admin_context())


@admin_bp.route('/users/new', methods=['GET', 'POST'])
@login_required
@admin_required
def user_new():
    form = UserCreateForm()
    if form.validate_on_submit():
        # Only super admin can create admins
        if form.role.data in ['admin', 'super_admin'] and not current_user.is_super_admin:
            flash('Only Super Admins can create admin accounts.', 'danger')
            return render_template('admin/user_form.html', form=form, action='Create', ctx=admin_context())

        try:
            assigned = [s.strip() for s in (form.assigned_projects.data or '').split(',') if s.strip()]
            user = User.create(
                email=form.email.data,
                password=form.password.data,
                first_name=form.first_name.data,
                last_name=form.last_name.data,
                role=form.role.data,
                organization=form.organization.data or '',
                phone=form.phone.data or '',
            )
            if assigned:
                mongo.db.users.update_one(
                    {'_id': user._id},
                    {'$set': {'assigned_projects': assigned, 'must_change_password': True}}
                )
            audit_log('user_created', {'email': form.email.data, 'role': form.role.data})
            flash(f'User {user.email} created. They will be prompted to change their password on first login.', 'success')
            return redirect(url_for('admin.users'))
        except ValueError as e:
            flash(str(e), 'danger')

    return render_template('admin/user_form.html', form=form, action='Create', ctx=admin_context())


@admin_bp.route('/users/<user_id>/toggle-active', methods=['POST'])
@login_required
@admin_required
def user_toggle_active(user_id):
    try:
        user_doc = mongo.db.users.find_one({'_id': ObjectId(user_id)})
        if not user_doc:
            abort(404)
        # Cannot deactivate yourself
        if str(user_doc['_id']) == str(current_user._id):
            flash('You cannot deactivate your own account.', 'danger')
            return redirect(url_for('admin.users'))

        new_status = not user_doc.get('is_active', True)
        mongo.db.users.update_one({'_id': ObjectId(user_id)}, {'$set': {'is_active': new_status}})
        audit_log('user_status_toggled', {'user_id': user_id, 'new_status': new_status})
        status_text = 'activated' if new_status else 'deactivated'
        flash(f"User account {status_text}.", 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    return redirect(url_for('admin.users'))


# ─── Impact Metrics ───────────────────────────────────────────────────────────

@admin_bp.route('/impact-metrics')
@login_required
@admin_required
def impact_metrics():
    metrics = list(mongo.db.impact_metrics.find())
    form = ImpactMetricForm()
    return render_template('admin/impact_metrics.html', metrics=metrics, form=form, ctx=admin_context())


@admin_bp.route('/impact-metrics/update/<metric_id>', methods=['POST'])
@login_required
@admin_required
def update_metric(metric_id):
    try:
        value = int(request.form.get('value', 0))
        mongo.db.impact_metrics.update_one(
            {'_id': ObjectId(metric_id)},
            {'$set': {'value': value, 'updated_at': datetime.utcnow(), 'updated_by': str(current_user._id)}}
        )
        audit_log('metric_updated', {'metric_id': metric_id, 'value': value})
        flash('Impact metric updated.', 'success')
    except Exception as e:
        flash(f'Update failed: {e}', 'danger')
    return redirect(url_for('admin.impact_metrics'))


# ─── Contact submissions ──────────────────────────────────────────────────────

@admin_bp.route('/contacts')
@login_required
@admin_required
def contacts():
    status_filter = request.args.get('status', '')
    query = {'status': status_filter} if status_filter else {}
    items = list(mongo.db.contact_submissions.find(query).sort('created_at', -1))
    return render_template('admin/contacts.html', submissions=items,
                           status_filter=status_filter, ctx=admin_context())


@admin_bp.route('/contacts/<sub_id>/mark-resolved', methods=['POST'])
@login_required
@admin_required
def mark_contact_resolved(sub_id):
    mongo.db.contact_submissions.update_one(
        {'_id': ObjectId(sub_id)},
        {'$set': {'status': 'resolved', 'resolved_by': str(current_user._id), 'resolved_at': datetime.utcnow()}}
    )
    flash('Marked as resolved.', 'success')
    return redirect(url_for('admin.contacts'))


# ─── Newsletter ───────────────────────────────────────────────────────────────

@admin_bp.route('/newsletter')
@login_required
@admin_required
def newsletter():
    subscribers = list(mongo.db.newsletter.find({'active': True}).sort('subscribed_at', -1))
    return render_template('admin/newsletter.html', subscribers=subscribers, ctx=admin_context())


# ─── Audit Logs ───────────────────────────────────────────────────────────────

@admin_bp.route('/audit-logs')
@login_required
@super_admin_required
def audit_logs():
    page = max(1, request.args.get('page', 1, type=int))
    per_page = 50
    total = mongo.db.audit_logs.count_documents({})
    logs = list(mongo.db.audit_logs.find().sort('timestamp', -1)
                .skip((page - 1) * per_page).limit(per_page))
    total_pages = (total + per_page - 1) // per_page
    return render_template('admin/audit_logs.html',
                           logs=logs, page=page, total_pages=total_pages, ctx=admin_context())


# ─── Documents ───────────────────────────────────────────────────────────────

@admin_bp.route('/documents')
@login_required
@admin_required
def documents():
    docs = list(mongo.db.documents.find().sort('uploaded_at', -1))
    return render_template('admin/documents.html', documents=docs, ctx=admin_context())


@admin_bp.route('/documents/<doc_id>/delete', methods=['POST'])
@login_required
@admin_required
def document_delete(doc_id):
    try:
        doc = mongo.db.documents.find_one({'_id': ObjectId(doc_id)})
        if doc:
            # Remove file
            file_path = os.path.join(
                current_app.config['UPLOAD_FOLDER'], 'documents', doc['filename']
            )
            if os.path.exists(file_path):
                os.remove(file_path)
            mongo.db.documents.delete_one({'_id': ObjectId(doc_id)})
            audit_log('document_deleted', {'doc_id': doc_id, 'title': doc.get('title', '')})
            flash('Document deleted.', 'success')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    return redirect(url_for('admin.documents'))


# ─── API ──────────────────────────────────────────────────────────────────────

@admin_bp.route('/api/stats')
@login_required
@admin_required
def api_stats():
    return jsonify(admin_context())


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _unique_slug(base_slug, collection):
    slug = base_slug
    i = 1
    while mongo.db[collection].find_one({'slug': slug}):
        slug = f"{base_slug}-{i}"
        i += 1
    return slug
