"""
AquaServe Consulting Ltd - WSGI Entry Point
Development: python run.py
Production:  gunicorn -w 4 -b 0.0.0.0:8000 "run:application"
"""
import os
from app import create_app

application = create_app(os.environ.get('FLASK_ENV', 'development'))

if __name__ == '__main__':
    application.run(
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5000)),
        debug=application.config.get('DEBUG', False),
    )
