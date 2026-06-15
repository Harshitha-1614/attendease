import sys
import os

# Root of project (two levels up from netlify/functions/)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

# Add installed packages first, then project root
PACKAGES = os.path.join(os.path.dirname(__file__), 'packages')
sys.path.insert(0, PACKAGES)
sys.path.insert(1, ROOT)

from serverless_wsgi import handle_request

# Tell Flask where templates and static files live
os.environ.setdefault('FLASK_TEMPLATE_FOLDER', os.path.join(ROOT, 'templates'))
os.environ.setdefault('FLASK_STATIC_FOLDER',   os.path.join(ROOT, 'static'))
os.environ.setdefault('NETLIFY', 'true')

from app import app, init_db   # imports the main Flask app

# Cold-start: initialise DB (goes to /tmp on Netlify)
init_db()

def handler(event, context):
    return handle_request(app, event, context)
