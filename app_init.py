from dotenv import load_dotenv
load_dotenv()

from flask import Flask, session, request, redirect, url_for
from models.models import db, User, UserRole
from werkzeug.security import check_password_hash
import os
import logging
import sys

app = Flask(__name__, static_folder='static')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('app_initialization.log')
    ]
)
logger = logging.getLogger(__name__)

# Suppress SQLAlchemy query/pool chatter — real errors still surface at WARNING+
logging.getLogger('sqlalchemy.engine').setLevel(logging.WARNING)
logging.getLogger('sqlalchemy.pool').setLevel(logging.WARNING)

secret_key = os.environ.get('FLASK_SECRET_KEY', '')
if not secret_key:
    logger.warning("No FLASK_SECRET_KEY set — using a generated ephemeral key (sessions will not survive restarts)")
    secret_key = os.urandom(64).hex()

app.secret_key = secret_key

database_url = os.environ.get('DATABASE_URL')

if database_url:
    # Normalise legacy postgres:// scheme and bare host strings to postgresql://
    if database_url.startswith('postgres://'):
        database_url = database_url.replace('postgres://', 'postgresql://', 1)
    if not database_url.startswith('postgresql://'):
        database_url = 'postgresql://' + database_url.split('://')[-1]
    
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    logger.info(f"Using PostgreSQL database: {database_url.split('@')[-1]}")
else:
    sqlite_path = 'sqlite:///' + os.path.abspath('database.sqlite')
    app.config['SQLALCHEMY_DATABASE_URI'] = sqlite_path
    logger.info(f"Using SQLite database at: {sqlite_path}")


# ---------------------------------------------------------------------------
# Static cache busting
# Stylesheets and scripts were served with no version marker, so a browser
# held on to old CSS and edits appeared not to take effect. Appending each
# file's modification time makes the URL change whenever the file does.
# ---------------------------------------------------------------------------
@app.context_processor
def _override_url_for():
    def versioned_url_for(endpoint, **values):
        if endpoint == 'static':
            filename = values.get('filename')
            if filename:
                path = os.path.join(app.static_folder, filename)
                try:
                    values['v'] = int(os.stat(path).st_mtime)
                except OSError:
                    pass
        return url_for(endpoint, **values)
    return dict(url_for=versioned_url_for)


app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_POOL_SIZE'] = 5
app.config['SQLALCHEMY_MAX_OVERFLOW'] = 10
app.config['SQLALCHEMY_POOL_TIMEOUT'] = 20
app.config['SQLALCHEMY_POOL_RECYCLE'] = 3600

# Werkzeug spools a multipart body to disk before any view function runs, so a
# size check inside the view happens too late to stop a huge upload. This
# ceiling is enforced while the body is still being read. It sits well above
# the 2 MB avatar limit (checked separately in routes.py) so that admin bulk
# user imports of CSV/Excel sheets keep working.
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

ADMIN_SIGNUP_KEY = os.environ.get('ADMIN_SIGNUP_KEY', 'default_admin_key')

try:
    db.init_app(app)
    logger.info("Database initialization completed.")
except Exception as e:
    logger.error(f"Database initialization failed: {e}")
    raise

def verify_password(user, password):
    """Verify the user's password."""
    if not user or not user.password_hash:
        return False
    return check_password_hash(user.password_hash, password)

def check_admin_exists():
    """Check if any admin user exists in the system."""
    return User.query.filter_by(role=UserRole.ADMIN).first() is not None

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login_route'))
        return f(*args, **kwargs)
    return decorated_function

@app.after_request
def create_or_update_user(response):
    if 'user' in session and 'user_email' in session['user']:
        from database_operations.database_operations import normalize_email, find_user_by_email
        email = normalize_email(session['user']['user_email'])
        profile_picture = session['user'].get('photo_url')
        with app.app_context():
            admin_exists = User.query.filter_by(role=UserRole.ADMIN).first() is not None

            user = find_user_by_email(email)
            if not user:
                role = UserRole.ADMIN if not admin_exists else UserRole.EMPLOYEE
                new_user = User(
                    email=email,
                    profile_picture=profile_picture,
                    role=role,
                    is_active=True
                )
                db.session.add(new_user)
                db.session.commit()
                logging.info(f"Created new user: {email} with role: {role}")
                session['user_role'] = role
            else:
                # The row is the source of truth for the avatar; the session
                # only holds this browser's copy. Syncing row <- session let a
                # stale cookie in a second signed-in browser undo a photo
                # uploaded from the first, and repoint the row at a file that
                # upload had already deleted. Refresh the cookie from the row.
                if user.profile_picture != profile_picture:
                    session['user'] = dict(session['user'],
                                           photo_url=user.profile_picture)

                if not admin_exists and user.role != UserRole.ADMIN:
                    user.role = UserRole.ADMIN
                    db.session.commit()
                    logging.info(f"Elevated existing user {email} to admin role")

                session['user_role'] = user.role

    # Every authenticated page/response is session- and role-specific (e.g.
    # which buttons a ticket shows). Without this, browsers can serve a
    # cached copy of an earlier user's page -- including its inline JS -- to
    # whoever's logged in now, on the same URL, without a fresh request ever
    # reaching the server. That's what caused Reassign to visually appear for
    # an account the live API correctly returned can_reassign=false for.
    if 'user' in session:
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
        response.headers['Pragma'] = 'no-cache'
    # Uploaded avatars are served from this same origin, so never let a browser
    # second-guess the declared content type of anything we hand back.
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    return response