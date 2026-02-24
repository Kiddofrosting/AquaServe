"""
Public Blueprint - public-facing website routes
"""
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, abort
from bson import ObjectId
from app import mongo, limiter
from app.forms import ContactForm, NewsletterForm
from app.utils.helpers import sanitize_text, send_contact_notification, audit_log

public_bp = Blueprint('public', __name__)


@public_bp.route('/')
def home():
    # Impact metrics
    metrics = {m['key']: m for m in mongo.db.impact_metrics.find()}

    # Featured projects
    projects = list(mongo.db.projects.find({'featured': True}).sort('year', -1).limit(3))

    # Latest insights
    insights = list(mongo.db.insights.find({'published': True}).sort('created_at', -1).limit(3)) if 'insights' in mongo.db.list_collection_names() else []

    # Partners
    partners = list(mongo.db.partners.find({'active': True}).sort('order', 1)) if 'partners' in mongo.db.list_collection_names() else []

    newsletter_form = NewsletterForm()
    return render_template('public/home.html',
                           metrics=metrics,
                           projects=projects,
                           insights=insights,
                           partners=partners,
                           newsletter_form=newsletter_form)


@public_bp.route('/about')
def about():
    team = list(mongo.db.team.find({'active': True}).sort('order', 1)) if 'team' in mongo.db.list_collection_names() else []
    return render_template('public/about.html', team=team)


@public_bp.route('/services')
def services():
    services = list(mongo.db.services.find().sort('order', 1))
    return render_template('public/services.html', services=services)


@public_bp.route('/services/<slug>')
def service_detail(slug):
    service = mongo.db.services.find_one({'slug': slug})
    if not service:
        abort(404)
    # Related projects
    related = list(mongo.db.projects.find({'sector': {'$regex': service['title'], '$options': 'i'}}).limit(3))
    return render_template('public/service_detail.html', service=service, related_projects=related)


@public_bp.route('/projects')
def projects():
    page = max(1, request.args.get('page', 1, type=int))
    per_page = current_app.config.get('PROJECTS_PER_PAGE', 9)

    # Filters
    year = request.args.get('year', type=int)
    sector = request.args.get('sector', '')
    donor = request.args.get('donor', '')
    country = request.args.get('country', '')
    status = request.args.get('status', '')

    query = {}
    if year:
        query['year'] = year
    if sector:
        query['sector'] = sector
    if donor:
        query['donor'] = {'$regex': donor, '$options': 'i'}
    if country:
        query['country'] = {'$regex': country, '$options': 'i'}
    if status:
        query['status'] = status

    total = mongo.db.projects.count_documents(query)
    items = list(mongo.db.projects.find(query).sort('year', -1).skip((page - 1) * per_page).limit(per_page))
    total_pages = (total + per_page - 1) // per_page

    # Filter options
    all_years = sorted(mongo.db.projects.distinct('year'), reverse=True)
    all_sectors = sorted(mongo.db.projects.distinct('sector'))
    all_donors = sorted(mongo.db.projects.distinct('donor'))

    return render_template('public/projects.html',
                           projects=items,
                           page=page,
                           total_pages=total_pages,
                           total=total,
                           has_prev=page > 1,
                           has_next=page < total_pages,
                           all_years=all_years,
                           all_sectors=all_sectors,
                           all_donors=all_donors,
                           filters={'year': year, 'sector': sector, 'donor': donor, 'country': country, 'status': status})


@public_bp.route('/projects/<slug>')
def project_detail(slug):
    project = mongo.db.projects.find_one({'slug': slug})
    if not project:
        abort(404)
    # Public documents only
    docs = list(mongo.db.documents.find({'project_id': str(project['_id']), 'access_level': 'public'}))
    return render_template('public/project_detail.html', project=project, documents=docs)


@public_bp.route('/impact')
def impact():
    metrics = list(mongo.db.impact_metrics.find())
    projects_with_coords = list(mongo.db.projects.find(
        {'lat': {'$exists': True}, 'lng': {'$exists': True}},
        {'title': 1, 'location': 1, 'lat': 1, 'lng': 1, 'beneficiaries': 1, 'year': 1, 'slug': 1, 'status': 1}
    ))
    # Stats by year
    pipeline = [
        {'$group': {'_id': '$year', 'count': {'$sum': 1}, 'total_bene': {'$sum': '$beneficiaries'}}},
        {'$sort': {'_id': 1}}
    ]
    yearly_stats = list(mongo.db.projects.aggregate(pipeline))

    # Stats by sector
    sector_pipeline = [
        {'$group': {'_id': '$sector', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}}
    ]
    sector_stats = list(mongo.db.projects.aggregate(sector_pipeline))

    return render_template('public/impact.html',
                           metrics=metrics,
                           map_projects=projects_with_coords,
                           yearly_stats=yearly_stats,
                           sector_stats=sector_stats)


@public_bp.route('/partners')
def partners():
    partners = list(mongo.db.partners.find({'active': True}).sort('order', 1)) if 'partners' in mongo.db.list_collection_names() else []
    return render_template('public/partners.html', partners=partners)


@public_bp.route('/insights')
def insights():
    page = max(1, request.args.get('page', 1, type=int))
    per_page = 6
    category = request.args.get('category', '')
    query = {'published': True}
    if category:
        query['category'] = category
    total = mongo.db.insights.count_documents(query)
    items = list(mongo.db.insights.find(query).sort('created_at', -1).skip((page - 1) * per_page).limit(per_page))
    total_pages = (total + per_page - 1) // per_page
    categories = mongo.db.insights.distinct('category', {'published': True})
    return render_template('public/insights.html',
                           insights=items, page=page, total_pages=total_pages,
                           categories=categories, current_category=category)


@public_bp.route('/insights/<slug>')
def insight_detail(slug):
    item = mongo.db.insights.find_one({'slug': slug, 'published': True})
    if not item:
        abort(404)
    return render_template('public/insight_detail.html', insight=item)


@public_bp.route('/careers')
def careers():
    jobs = list(mongo.db.jobs.find({'active': True}).sort('posted_at', -1)) if 'jobs' in mongo.db.list_collection_names() else []
    return render_template('public/careers.html', jobs=jobs)


@public_bp.route('/contact', methods=['GET', 'POST'])
@limiter.limit("10 per hour")
def contact():
    form = ContactForm()
    if form.validate_on_submit():
        submission = {
            'name': sanitize_text(form.name.data, 100),
            'email': form.email.data.lower().strip(),
            'organization': sanitize_text(form.organization.data or '', 150),
            'phone': sanitize_text(form.phone.data or '', 20),
            'inquiry_type': form.inquiry_type.data,
            'subject': sanitize_text(form.subject.data, 200),
            'message': sanitize_text(form.message.data, 3000),
            'ip_address': request.remote_addr,
            'user_agent': request.headers.get('User-Agent', '')[:200],
            'status': 'new',
            'created_at': datetime.utcnow(),
        }
        mongo.db.contact_submissions.insert_one(submission)

        # Send notification email (non-blocking)
        try:
            send_contact_notification(submission)
        except Exception:
            pass

        flash('Thank you! Your message has been received. We will respond within 2 business days.', 'success')
        return redirect(url_for('public.contact'))

    return render_template('public/contact.html', form=form)


@public_bp.route('/newsletter/subscribe', methods=['POST'])
@limiter.limit("5 per hour")
def newsletter_subscribe():
    form = NewsletterForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        name = sanitize_text(form.name.data or '', 100)
        try:
            mongo.db.newsletter.update_one(
                {'email': email},
                {'$set': {'email': email, 'name': name, 'subscribed_at': datetime.utcnow(), 'active': True}},
                upsert=True
            )
            flash('Successfully subscribed to our newsletter!', 'success')
        except Exception:
            flash('You are already subscribed.', 'info')
    return redirect(request.referrer or url_for('public.home'))


@public_bp.route('/privacy')
def privacy():
    return render_template('public/privacy.html')


@public_bp.route('/compliance')
def compliance():
    return render_template('public/compliance.html')


# ─── API endpoints for dashboard ──────────────────────────────────────────────

@public_bp.route('/api/impact-metrics')
def api_impact_metrics():
    metrics = list(mongo.db.impact_metrics.find({}, {'_id': 0}))
    return jsonify(metrics)


@public_bp.route('/api/projects/map')
def api_projects_map():
    projects = list(mongo.db.projects.find(
        {'lat': {'$exists': True}, 'lng': {'$exists': True}},
        {'title': 1, 'location': 1, 'lat': 1, 'lng': 1, 'beneficiaries': 1,
         'year': 1, 'slug': 1, 'status': 1, 'sector': 1, '_id': 0}
    ))
    return jsonify(projects)
