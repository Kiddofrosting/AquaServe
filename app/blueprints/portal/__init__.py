"""
Portal Blueprint - secure partner/donor document portal
"""
import os
from datetime import datetime
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, send_file, abort, current_app)
from flask_login import login_required, current_user
from bson import ObjectId
from app import mongo, limiter
from app.forms import DocumentUploadForm
from app.utils.helpers import audit_log, save_uploaded_file, role_required

portal_bp = Blueprint('portal', __name__)


def _can_access_doc(doc):
    """Check if current user can access a document"""
    level = doc.get('access_level', 'admin')
    if level == 'public':
        return True
    if not current_user.is_authenticated:
        return False
    if current_user.is_admin:
        return True
    if level == 'partner':
        return current_user.role in ['partner', 'project_manager', 'admin', 'super_admin']
    return False


@portal_bp.route('/dashboard')
@login_required
def dashboard():
    # Get user's accessible projects
    if current_user.is_admin:
        projects = list(mongo.db.projects.find().sort('year', -1))
    elif current_user.assigned_projects:
        projects = list(mongo.db.projects.find(
            {'slug': {'$in': current_user.assigned_projects}}
        ).sort('year', -1))
    else:
        projects = []

    # Recent documents accessible to user
    if current_user.is_admin:
        doc_query = {}
    elif current_user.role == 'project_manager':
        doc_query = {'access_level': {'$in': ['public', 'partner']}}
    else:
        doc_query = {'access_level': {'$in': ['public', 'partner']}}

    recent_docs = list(mongo.db.documents.find(doc_query).sort('uploaded_at', -1).limit(10))

    # Activity: recent audit logs for this user
    recent_activity = list(mongo.db.audit_logs.find(
        {'user_id': str(current_user._id)}
    ).sort('timestamp', -1).limit(20))

    return render_template('portal/dashboard.html',
                           projects=projects,
                           recent_docs=recent_docs,
                           recent_activity=recent_activity)


@portal_bp.route('/documents')
@login_required
def documents():
    page = max(1, request.args.get('page', 1, type=int))
    per_page = current_app.config.get('DOCS_PER_PAGE', 20)

    # Build access query
    if current_user.is_admin:
        query = {}
    else:
        query = {'access_level': {'$in': ['public', 'partner']}}

    # Filters
    doc_type = request.args.get('type', '')
    project_id = request.args.get('project', '')
    if doc_type:
        query['document_type'] = doc_type
    if project_id:
        query['project_id'] = project_id

    total = mongo.db.documents.count_documents(query)
    docs = list(mongo.db.documents.find(query).sort('uploaded_at', -1)
                .skip((page - 1) * per_page).limit(per_page))
    total_pages = (total + per_page - 1) // per_page

    # Enrich with project names
    for doc in docs:
        if doc.get('project_id'):
            try:
                proj = mongo.db.projects.find_one({'_id': ObjectId(doc['project_id'])}, {'title': 1})
                doc['project_title'] = proj['title'] if proj else 'Unknown Project'
            except Exception:
                doc['project_title'] = ''

    doc_types = mongo.db.documents.distinct('document_type')
    projects_list = list(mongo.db.projects.find({}, {'_id': 1, 'title': 1}))

    return render_template('portal/documents.html',
                           documents=docs,
                           page=page,
                           total_pages=total_pages,
                           doc_types=doc_types,
                           projects_list=projects_list,
                           filters={'type': doc_type, 'project': project_id})


@portal_bp.route('/documents/download/<doc_id>')
@login_required
@limiter.limit("60 per hour")
def download_document(doc_id):
    try:
        doc = mongo.db.documents.find_one({'_id': ObjectId(doc_id)})
    except Exception:
        abort(404)

    if not doc:
        abort(404)

    if not _can_access_doc(doc):
        audit_log('unauthorized_download_attempt', {'doc_id': doc_id})
        abort(403)

    file_path = os.path.join(
        current_app.config['UPLOAD_FOLDER'],
        'documents',
        doc['filename']
    )

    if not os.path.exists(file_path):
        flash('File not found. Please contact an administrator.', 'danger')
        return redirect(url_for('portal.documents'))

    # Log download
    audit_log('document_downloaded', {'doc_id': doc_id, 'doc_title': doc.get('title', '')})
    mongo.db.documents.update_one(
        {'_id': ObjectId(doc_id)},
        {'$inc': {'download_count': 1}, '$push': {
            'download_log': {
                'user_id': str(current_user._id),
                'user_email': current_user.email,
                'downloaded_at': datetime.utcnow(),
            }
        }}
    )

    return send_file(
        file_path,
        as_attachment=True,
        download_name=doc.get('original_filename', doc['filename'])
    )


@portal_bp.route('/documents/upload', methods=['GET', 'POST'])
@login_required
@role_required('super_admin', 'admin', 'project_manager')
def upload_document():
    form = DocumentUploadForm()

    # Populate project choices
    projects = list(mongo.db.projects.find({}, {'_id': 1, 'title': 1}))

    if form.validate_on_submit():
        try:
            filename, file_path, sha256 = save_uploaded_file(
                form.file.data, subfolder='documents'
            )
            doc = {
                'title': form.title.data.strip(),
                'description': form.description.data or '',
                'project_id': form.project_id.data or '',
                'document_type': form.document_type.data,
                'access_level': form.access_level.data,
                'filename': filename,
                'original_filename': form.file.data.filename,
                'file_sha256': sha256,
                'file_size': os.path.getsize(file_path),
                'uploaded_by': str(current_user._id),
                'uploader_email': current_user.email,
                'uploaded_at': datetime.utcnow(),
                'download_count': 0,
                'download_log': [],
            }
            mongo.db.documents.insert_one(doc)
            audit_log('document_uploaded', {'title': doc['title'], 'access_level': doc['access_level']})
            flash('Document uploaded successfully.', 'success')
            return redirect(url_for('portal.documents'))
        except ValueError as e:
            flash(str(e), 'danger')
        except Exception as e:
            current_app.logger.error(f"Upload error: {e}")
            flash('Upload failed. Please try again.', 'danger')

    return render_template('portal/upload_document.html', form=form, projects=projects)


@portal_bp.route('/profile')
@login_required
def profile():
    activity = list(mongo.db.audit_logs.find(
        {'user_id': str(current_user._id)}
    ).sort('timestamp', -1).limit(30))
    return render_template('portal/profile.html', activity=activity)
