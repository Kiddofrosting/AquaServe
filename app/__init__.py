"""
AquaServe Consulting Ltd - Flask Application Factory
Production-grade WASH consultancy web platform
"""
import os
import logging
from datetime import datetime
from flask import Flask, render_template
from flask_login import LoginManager
from flask_mail import Mail
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_pymongo import PyMongo
from flask_bcrypt import Bcrypt
from flask_talisman import Talisman

# Extension instances
mongo = PyMongo()
bcrypt = Bcrypt()
login_manager = LoginManager()
mail = Mail()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address)

def create_app(config_name=None):
    """Application factory pattern"""
    app = Flask(__name__, instance_relative_config=True)

    # Load configuration
    from config.settings import config
    config_name = config_name or os.environ.get('FLASK_ENV', 'development')
    app.config.from_object(config[config_name])

    # Ensure instance folder exists
    try:
        os.makedirs(app.instance_path, exist_ok=True)
        os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)
    except OSError:
        pass

    # Initialize extensions
    mongo.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # Security headers via Talisman (relaxed CSP for dev)
    csp = {
        'default-src': ["'self'"],
        'script-src': ["'self'", "'unsafe-inline'", "cdn.jsdelivr.net", "cdnjs.cloudflare.com", "cdn.plot.ly"],
        'style-src': ["'self'", "'unsafe-inline'", "cdn.jsdelivr.net", "fonts.googleapis.com", "cdnjs.cloudflare.com"],
        'font-src': ["'self'", "fonts.gstatic.com", "cdnjs.cloudflare.com"],
        'img-src': ["'self'", "data:", "*.openstreetmap.org"],
        'connect-src': ["'self'"],
        'frame-src': ["'none'"],
        'object-src': ["'none'"],
    }
    Talisman(
        app,
        content_security_policy=csp,
        force_https=app.config.get('FORCE_HTTPS', False),
        strict_transport_security=app.config.get('FORCE_HTTPS', False),
        session_cookie_secure=app.config.get('FORCE_HTTPS', False),
        session_cookie_http_only=True,
        referrer_policy='strict-origin-when-cross-origin',
        x_content_type_options=True,
        x_xss_protection=True,
        frame_options='DENY',
    )

    # Login manager config
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'
    login_manager.session_protection = 'strong'

    @login_manager.user_loader
    def load_user(user_id):
        from app.models.user import User
        return User.get_by_id(user_id)

    # Register blueprints
    from app.blueprints.public import public_bp
    from app.blueprints.auth import auth_bp
    from app.blueprints.portal import portal_bp
    from app.blueprints.admin import admin_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(portal_bp, url_prefix='/portal')
    app.register_blueprint(admin_bp, url_prefix='/admin')

    # Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(429)
    def rate_limit_exceeded(e):
        return render_template('errors/429.html'), 429

    @app.errorhandler(500)
    def server_error(e):
        return render_template('errors/500.html'), 500

    # Template globals
    @app.context_processor
    def inject_globals():
        return {
            'year': datetime.utcnow().year,
            'company_name': 'AquaServe Consulting Ltd',
        }

    # Setup logging
    if not app.debug:
        logging.basicConfig(level=logging.INFO)
        app.logger.setLevel(logging.INFO)

    # Initialize DB with seed data on first run
    with app.app_context():
        _init_db()

    return app


def _init_db():
    """Initialize MongoDB collections and indexes"""
    try:
        db = mongo.db

        # Create unique indexes
        db.users.create_index('email', unique=True)
        db.projects.create_index('slug', unique=True)
        db.newsletter.create_index('email', unique=True)
        db.contact_submissions.create_index('created_at')
        db.audit_logs.create_index([('user_id', 1), ('timestamp', -1)])
        db.documents.create_index([('project_id', 1), ('uploaded_at', -1)])
        db.impact_metrics.create_index('key', unique=True)

        # Seed impact metrics if not present
        if db.impact_metrics.count_documents({}) == 0:
            db.impact_metrics.insert_many([
                {'key': 'projects_completed', 'value': 47, 'label': 'Projects Completed', 'icon': 'fa-project-diagram'},
                {'key': 'counties_covered', 'value': 23, 'label': 'Counties Covered', 'icon': 'fa-map-marker-alt'},
                {'key': 'beneficiaries_reached', 'value': 850000, 'label': 'Beneficiaries Reached', 'icon': 'fa-users'},
                {'key': 'years_experience', 'value': 12, 'label': 'Years of Experience', 'icon': 'fa-calendar-check'},
            ])

        # Seed sample projects if not present
        if db.projects.count_documents({}) == 0:
            from datetime import datetime
            db.projects.insert_many([
                {
                    'title': 'School WASH Upgrade Initiative',
                    'slug': 'school-wash-upgrade-turkana-2023',
                    'client': 'UNICEF Kenya',
                    'donor': 'UNICEF',
                    'location': 'Turkana County',
                    'country': 'Kenya',
                    'year': 2023,
                    'sector': 'Education WASH',
                    'status': 'completed',
                    'problem_statement': 'Over 15,000 school children in Turkana lacked access to safe water and sanitation facilities, contributing to high disease burden and absenteeism.',
                    'intervention': 'Designed and implemented WASH facilities in 42 schools including rainwater harvesting systems, VIP latrines, and hygiene promotion programs.',
                    'outcomes': ['42 schools equipped with safe water access', '15,200 students benefiting', '60% reduction in waterborne diseases', '95% latrine coverage achieved'],
                    'beneficiaries': 15200,
                    'budget_usd': 750000,
                    'lat': 3.1165,
                    'lng': 35.5975,
                    'featured': True,
                    'created_at': datetime.utcnow(),
                },
                {
                    'title': 'Rural Hygiene Promotion Campaign',
                    'slug': 'rural-hygiene-promotion-kisii-2024',
                    'client': 'WaterAid',
                    'donor': 'WaterAid',
                    'location': 'Kisii County',
                    'country': 'Kenya',
                    'year': 2024,
                    'sector': 'Community WASH',
                    'status': 'ongoing',
                    'problem_statement': 'Rural communities in Kisii lacked behavior change knowledge around handwashing and sanitation, with open defecation rates at 40%.',
                    'intervention': 'Community-led total sanitation (CLTS) approach with trained village health workers, mobile hygiene units, and radio campaigns.',
                    'outcomes': ['120 villages reached', '45,000 community members engaged', 'ODF status achieved in 78 villages', '35% reduction in diarrheal disease'],
                    'beneficiaries': 45000,
                    'budget_usd': 320000,
                    'lat': -0.6817,
                    'lng': 34.7680,
                    'featured': True,
                    'created_at': datetime.utcnow(),
                },
                {
                    'title': 'Arid Lands Water Security Assessment',
                    'slug': 'arid-lands-water-security-2023',
                    'client': 'GIZ Kenya',
                    'donor': 'GIZ',
                    'location': 'Marsabit & Wajir Counties',
                    'country': 'Kenya',
                    'year': 2023,
                    'sector': 'Water Security',
                    'status': 'completed',
                    'problem_statement': 'Climate change threatens pastoralist water sources in ASAL counties requiring comprehensive assessment for resilient infrastructure planning.',
                    'intervention': 'Hydrogeological surveys, community water mapping, climate vulnerability assessments, and infrastructure investment planning reports.',
                    'outcomes': ['12 water sources mapped', '8 boreholes recommended for rehabilitation', 'Climate adaptation plan developed', '2 county water master plans produced'],
                    'beneficiaries': 28000,
                    'budget_usd': 180000,
                    'lat': 2.3284,
                    'lng': 37.9899,
                    'featured': False,
                    'created_at': datetime.utcnow(),
                },
            ])

        # Seed services
        if db.services.count_documents({}) == 0:
            db.services.insert_many([
                {
                    'title': 'Program Design',
                    'slug': 'program-design',
                    'icon': 'fa-drafting-compass',
                    'short_desc': 'Evidence-based program design grounded in community needs and donor requirements.',
                    'description': 'We develop rigorous, evidence-based WASH programs from inception through to full implementation planning. Our program design services ensure alignment with international standards, donor frameworks, and community realities.',
                    'deliverables': ['Feasibility Studies', 'Needs Assessments', 'Baseline Surveys', 'Risk Analysis Reports', 'Theory of Change Development', 'Logical Framework (LogFrame)'],
                    'methodology': 'We apply mixed-methods approaches combining quantitative surveys, qualitative interviews, and participatory community mapping to ensure designs are grounded in real community needs.',
                    'order': 1,
                },
                {
                    'title': 'Monitoring & Evaluation',
                    'slug': 'monitoring-evaluation',
                    'icon': 'fa-chart-line',
                    'short_desc': 'Rigorous impact measurement frameworks and real-time data systems.',
                    'description': 'Our M&E services provide donors and implementers with accurate, timely data on project progress and impact. We design and implement monitoring systems that generate actionable insights.',
                    'deliverables': ['M&E Frameworks', 'Data Collection Tools (KoBoToolbox, ODK)', 'Midline & Endline Evaluations', 'Real-time Dashboard Reporting', 'Third-Party Evaluations', 'WASH Data Analysis'],
                    'methodology': 'We combine mobile data collection, satellite imagery analysis, and community scorecards to provide comprehensive 360-degree evaluation of WASH interventions.',
                    'order': 2,
                },
                {
                    'title': 'Capacity Building',
                    'slug': 'capacity-building',
                    'icon': 'fa-users-cog',
                    'short_desc': 'Strengthening institutional and community capacities for sustainable WASH outcomes.',
                    'description': 'Sustainable WASH outcomes require strong local institutions. We design and deliver capacity building programs for government agencies, NGOs, and community organizations.',
                    'deliverables': ['Training Needs Assessments', 'Curriculum Development', 'Facilitator Training (TOT)', 'Community Health Worker Training', 'Gender Inclusion Frameworks', 'Institutional Strengthening Plans'],
                    'methodology': 'Adult learning principles guide our training design, with emphasis on practical skills, local language delivery, and post-training mentorship support.',
                    'order': 3,
                },
                {
                    'title': 'Technical Assistance',
                    'slug': 'technical-assistance',
                    'icon': 'fa-tools',
                    'short_desc': 'Engineering advisory and technical support for WASH infrastructure.',
                    'description': 'We provide specialist technical assistance across the WASH sector, from engineering advisory on water system design to hygiene promotion strategy development.',
                    'deliverables': ['Water System Assessments', 'Sanitation Technology Appraisals', 'Engineering Advisory Reports', 'Hygiene Promotion Strategies', 'WASH in Schools Assessments', 'Climate-WASH Integration'],
                    'methodology': 'Field-based technical assessments combined with remote sensing data analysis and community validation ensure our technical advice is both rigorous and contextually relevant.',
                    'order': 4,
                },
            ])

    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"DB init error: {e}")
