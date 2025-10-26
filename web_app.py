"""
Flask web application for MSU Voting System voter interface.
Provides voter registration, authentication, and voting functionality.
"""

import os
import json
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, jsonify
)
import jwt
import logging
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__)
app.secret_key = os.getenv(
    'FLASK_SECRET_KEY',
    'bf8e13b763f7b3e57111f8e63d136795666049db05822843d9151e255bb8b2f3'  # Replace in production
)

# Register chatbot blueprint AFTER app is created
from web_chatbot import chatbot_bp
app.register_blueprint(chatbot_bp)

# Imports from internal modules
from db import get_db, insert_record, select_records, update_record
from auth import authenticate, create_user, AuthenticationManager
from votes import voting_manager
from audit import audit_logger

# JWT Settings
JWT_SECRET = os.getenv(
    'JWT_SECRET_KEY',
    'bf8e13b763f7b3e57111f8e63d136795666049db05822843d9151e255bb8b2f3'  # Replace in production
)
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24

# Reports access configuration (admin-only when set to true)
REPORTS_ADMIN_ONLY = os.getenv('REPORTS_ADMIN_ONLY', 'false').lower() == 'true'

# ---------------- JWT Helpers ---------------- #

def create_jwt_token(user_session):
    """Create JWT token for user session."""
    payload = {
        'user_id': user_session['user_id'],
        'system_id': user_session['system_id'],
        'role': user_session['role'],
        'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS),
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_jwt_token(token):
    """Verify JWT token and return payload or None."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        logger.info("JWT expired")
    except jwt.InvalidTokenError:
        logger.warning("Invalid JWT token")
    return None

# ---------------- Decorators ---------------- #

def login_required(f):
    """Require authentication."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = session.get('jwt_token')
        if not token:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login'))

        user_payload = verify_jwt_token(token)
        if not user_payload:
            session.clear()
            flash('Your session has expired. Please log in again.', 'warning')
            return redirect(url_for('login'))

        session['user_data'] = {
            'user_id': user_payload['user_id'],
            'system_id': user_payload['system_id'],
            'role': user_payload['role']
        }
        return f(*args, **kwargs)
    return decorated

def voter_required(f):
    """Require voter role."""
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        user = session.get('user_data')
        if not user or user.get('role') != 'voter':
            flash('Access denied. This area is for voters only.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    """Require admin role."""
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        user = session.get('user_data')
        if not user or user.get('role') != 'admin':
            flash('Access denied. Admins only.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def reports_access_required(f):
    """Gate reports based on REPORTS_ADMIN_ONLY flag."""
    if REPORTS_ADMIN_ONLY:
        return admin_required(f)
    return voter_required(f)

# ---------------- Utility Helpers ---------------- #

def validate_system_id_format(system_id):
    """Validate System ID format: R[year][4digits][letter]."""
    return (
        len(system_id) == 10 and
        system_id.startswith('R') and
        system_id[1:5].isdigit() and
        system_id[5:9].isdigit() and
        system_id[9].isalpha()
    )

AuthenticationManager.validate_system_id_format = staticmethod(validate_system_id_format)

def get_user_vote_record(user_id, election_id):
    """
    Retrieve the voter's own vote record (confirmation token & timestamp)
    without exposing encrypted content. Uses the same hash logic as votes.py.
    """
    try:
        voter_hash = voting_manager._create_voter_hash(user_id, election_id)
        rows = select_records(
            'votes',
            where_clause='election_id = %s AND voter_hash = %s',
            where_params=[election_id, voter_hash],
            limit=1
        )
        if rows:
            vote = rows[0]
            return {
                'confirmation_token': vote.get('confirmation_token'),
                'cast_at': vote.get('cast_at')
            }
        return None
    except Exception as e:
        logger.exception(f"Error retrieving user vote record: {e}")
        return None

def build_election_context(election_id, user_id):
    """
    Construct data needed for election detail template.
    Returns dict or raises exception (caller handles).
    Includes defensive datetime handling, candidate query exception handling, and debug prints.
    """
    elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
    if not elections:
        raise ValueError("Election not found")

    election = elections[0]
    now = datetime.now()

    # Defensive conversion for start_date/end_date if they're strings
    start = election.get('start_date')
    end = election.get('end_date')
    try:
        if isinstance(start, str):
            start = datetime.fromisoformat(start)
    except Exception as e:
        logger.warning(f"Invalid start_date format: {start} ({e})")
        start = None
    try:
        if isinstance(end, str):
            end = datetime.fromisoformat(end)
    except Exception as e:
        logger.warning(f"Invalid end_date format: {end} ({e})")
        end = None

    is_active = (
        election['status'] == 'active' and
        start is not None and end is not None and
        start <= now <= end
    )

    has_voted = voting_manager.has_voted(user_id, election_id)
    user_vote = get_user_vote_record(user_id, election_id) if has_voted else None

    query = """
        SELECT c.id, c.manifesto, c.photo_path, u.system_id, u.email
        FROM candidates c
        JOIN users u ON c.user_id = u.id
        WHERE c.election_id = %s AND c.approval_status = 'approved'
        ORDER BY u.system_id
    """
    try:
        candidates = get_db().execute_query(query, [election_id], fetch_all=True)
    except Exception as e:
        logger.exception(f"Candidate query error: {e}")
        candidates = []

    statistics = None
    if election['status'] == 'completed':
        statistics = voting_manager.get_vote_statistics(election_id)

    # Debug prints for diagnosis
    logger.info(f"build_election_context: election={election}")
    logger.info(f"build_election_context: candidates={candidates}")
    logger.info(f"build_election_context: is_active={is_active}, has_voted={has_voted}, user_vote={user_vote}, statistics={statistics}")

    return {
        'election': election,
        'candidates': candidates,
        'is_active': is_active,
        'has_voted': has_voted,
        'user_vote': user_vote,
        'statistics': statistics
    }

# ---------------- Routes: Public ---------------- #

@app.route('/')
def index():
    """Landing page."""
    try:
        active_elections = select_records(
            'elections',
            where_clause="status = 'active' AND start_date <= NOW() AND end_date >= NOW()",
            order_by='created_at DESC'
        )
        total_voters = len(select_records('users', where_clause="role = 'voter'"))
        total_votes = len(select_records('votes'))
        return render_template(
            'index.html',
            active_elections=active_elections,
            total_users=total_voters,
            total_votes=total_votes
        )
    except Exception as e:
        logger.exception(f"Error loading home page: {e}")
        return render_template('index.html', active_elections=[], total_users=0, total_votes=0)

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Voter registration."""
    if request.method == 'POST':
        try:
            email = request.form.get('email', '').strip()
            password = request.form.get('password', '')
            confirm = request.form.get('confirm_password', '')
            security_question = request.form.get('security_question', '')
            security_answer = request.form.get('security_answer', '')

            if not all([email, password, confirm, security_question, security_answer]):
                flash('All fields are required.', 'danger')
                return render_template('register.html')

            if password != confirm:
                flash('Passwords do not match.', 'danger')
                return render_template('register.html')

            if len(password) < 8:
                flash('Password must be at least 8 characters long.', 'danger')
                return render_template('register.html')

            user_data = create_user(
                email=email,
                password=password,
                role='voter',
                security_question=security_question,
                security_answer=security_answer
            )

            audit_logger.log_action(
                user_id=None,
                action="VOTER_REGISTRATION",
                resource_type='user',
                resource_id=user_data.get('id'),
                details={'system_id': user_data.get('system_id'), 'email': email},
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )

            flash(f"Registration successful! Your System ID is: {user_data.get('system_id')}", 'success')
            return redirect(url_for('login'))
        except Exception as e:
            logger.exception(f"Registration error: {e}")
            flash('Registration failed. Please try again.', 'danger')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Voter login."""
    if request.method == 'POST':
        try:
            system_id = request.form.get('system_id', '').strip().upper()
            password = request.form.get('password', '')

            if not system_id or not password:
                flash('Please enter both System ID and password.', 'danger')
                return render_template('login.html')

            auth_user = authenticate(system_id, password)
            if auth_user and auth_user.get('role') == 'voter':
                session_user = {
                    'user_id': auth_user['id'],
                    'system_id': auth_user['system_id'],
                    'role': auth_user['role'],
                    'email': auth_user.get('email')
                }
                token = create_jwt_token(session_user)
                session['jwt_token'] = token
                session['user_data'] = session_user

                audit_logger.log_login(
                    user_id=session_user['user_id'],
                    system_id=session_user['system_id'],
                    success=True,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent')
                )
                flash(f"Welcome, {session_user['system_id']}!", 'success')
                return redirect(url_for('dashboard'))
            else:
                audit_logger.log_login(
                    user_id=None,
                    system_id=system_id,
                    success=False,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent')
                )
                flash('Invalid credentials or non-voter account.', 'danger')
        except Exception as e:
            logger.exception(f"Login error: {e}")
            flash('Login failed. Please try again.', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    """Logout current session."""
    user_data = session.get('user_data')
    if user_data:
        try:
            audit_logger.log_logout(
                user_id=user_data.get('user_id'),
                system_id=user_data.get('system_id'),
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
        except Exception as e:
            logger.warning(f"Logout audit logging failed: {e}")
    session.clear()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('index'))

# ---------------- Routes: Authenticated Voter ---------------- #

@app.route('/dashboard')
@voter_required
def dashboard():
    """Voter dashboard."""
    try:
        user = session['user_data']
        user_id = user['user_id']
        active = select_records(
            'elections',
            where_clause="status = 'active' AND start_date <= NOW() AND end_date >= NOW()",
            order_by='start_date ASC'
        )
        vote_history = []
        for e in active:
            vote_history.append({
                'election': e,
                'has_voted': voting_manager.has_voted(user_id, e['id'])
            })

        completed = select_records(
            'elections',
            where_clause="status = 'completed'",
            order_by='end_date DESC',
            limit=5
        )

        last_vote = session.get('last_vote')
        return render_template(
            'dashboard.html',
            user_data=user,
            active_elections=vote_history,
            completed_elections=completed,
            last_vote=last_vote
        )
    except Exception as e:
        logger.exception(f"Dashboard error: {e}")
        flash('Error loading dashboard.', 'danger')
        return redirect(url_for('index'))

@app.route('/elections')
@voter_required
def elections():
    """List all elections."""
    try:
        all_elections = select_records('elections', order_by='created_at DESC')
        return render_template('elections.html', elections=all_elections)
    except Exception as e:
        logger.exception(f"Elections page error: {e}")
        flash('Error loading elections.', 'danger')
        return redirect(url_for('dashboard'))

# ---------------- Reports & Analytics ---------------- #

@app.route('/reports')
@reports_access_required
def reports_home():
    """Reports landing page with links to analytics."""
    try:
        completed = select_records(
            'elections',
            where_clause="status = 'completed'",
            order_by='end_date DESC',
            limit=10
        )
        return render_template('reports.html', completed_elections=completed)
    except Exception as e:
        logger.exception(f"Reports home error: {e}")
        flash('Error loading reports.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/reports/election/<int:election_id>')
@reports_access_required
def election_report(election_id):
    """Election report page with visualizations."""
    try:
        # Basic stats
        stats = voting_manager.get_vote_statistics(election_id)
        # Results (aggregate per candidate)
        results = voting_manager.get_election_results(election_id)
        return render_template(
            'election_report.html',
            election_id=election_id,
            stats=stats or {},
            results=results or { 'candidates': [], 'total_votes': 0, 'election_title': '' }
        )
    except Exception as e:
        logger.exception(f"Election report error: {e}")
        flash('Error loading election report.', 'danger')
        return redirect(url_for('reports_home'))

@app.route('/api/election/<int:election_id>/timeseries')
@reports_access_required
def api_election_time_series(election_id):
    """Return per-candidate cumulative percentage time-series for an election."""
    try:
        interval = request.args.get('interval', 'hour').lower()
        data = voting_manager.get_election_time_series(election_id, interval=interval)
        return jsonify(data)
    except Exception as e:
        logger.exception(f"API time series error: {e}")
        return jsonify({'labels': [], 'series': []}), 500

@app.route('/api/election/<int:election_id>/summary')
@reports_access_required
def api_election_summary(election_id):
    """Voting summary report endpoint."""
    try:
        stats = voting_manager.get_vote_statistics(election_id) or {}
        results = voting_manager.get_election_results(election_id) or {}
        summary = {
            'election_id': election_id,
            'election_title': results.get('election_title'),
            'total_votes': stats.get('total_votes', 0),
            'eligible_voters': stats.get('eligible_voters', 0),
            'turnout_percentage': stats.get('turnout_percentage', 0),
            'top_candidates': [
                {
                    'candidate_id': c.get('candidate_id'),
                    'candidate_name': c.get('candidate_name'),
                    'votes': c.get('votes'),
                    'percentage': c.get('percentage')
                } for c in (results.get('candidates') or [])[:3]
            ]
        }
        return jsonify(summary)
    except Exception as e:
        logger.exception(f"API election summary error: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/api/election/<int:election_id>/results')
@reports_access_required
def api_election_results(election_id):
    """Election results report endpoint."""
    try:
        results = voting_manager.get_election_results(election_id) or {}
        return jsonify(results)
    except Exception as e:
        logger.exception(f"API election results error: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/reports/election/<int:election_id>/export')
@reports_access_required
def export_election_results(election_id):
    """Export election results in CSV or JSON format."""
    try:
        fmt = request.args.get('format', 'csv').lower()
        if fmt not in ('csv', 'json'):
            fmt = 'csv'
        data = voting_manager.export_results(election_id, format=fmt)
        if not data:
            return jsonify({'error': 'No data to export'}), 404

        filename = f"election_{election_id}_results.{fmt}"
        if fmt == 'json':
            return app.response_class(
                response=data,
                mimetype='application/json',
                headers={'Content-Disposition': f'attachment; filename={filename}'}
            )
        else:
            return app.response_class(
                response=data,
                mimetype='text/csv',
                headers={'Content-Disposition': f'attachment; filename={filename}'}
            )
    except Exception as e:
        logger.exception(f"Export results error: {e}")
        return jsonify({'error': 'Internal server error'}), 500

# ---------------- Feedback (Optional) ---------------- #

@app.route('/feedback', methods=['GET', 'POST'])
@voter_required
def feedback():
    """Submit and view feedback reports for continuous improvement."""
    try:
        if request.method == 'POST':
            msg = request.form.get('message', '').strip()
            category = request.form.get('category', '').strip() or None
            rating = request.form.get('rating')
            try:
                rating = int(rating) if rating else None
            except Exception:
                rating = None
            if not msg:
                flash('Please enter feedback message.', 'warning')
            else:
                insert_record('feedback', {
                    'user_id': session['user_data']['user_id'],
                    'category': category,
                    'message': msg,
                    'rating': rating
                })
                flash('Thank you for your feedback!', 'success')

        rows = select_records('feedback', order_by='created_at DESC', limit=50)
        return render_template('feedback.html', feedback_list=rows)
    except Exception as e:
        logger.exception(f"Feedback error: {e}")
        flash('Error handling feedback.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/election/<int:election_id>')
@voter_required
def election_detail(election_id):
    """Election details & voting form."""
    try:
        user_id = session['user_data']['user_id']
        ctx = build_election_context(election_id, user_id)
        logger.info(f"Election Detail: election={ctx['election']}")
        logger.info(f"Election Detail: candidates={ctx['candidates']}")
        logger.info(f"Election Detail: is_active={ctx['is_active']}, has_voted={ctx['has_voted']}, user_vote={ctx['user_vote']}, statistics={ctx['statistics']}")
        return render_template(
            'election_detail.html',
            election=ctx['election'],
            candidates=ctx['candidates'],
            is_active=ctx['is_active'],
            has_voted=ctx['has_voted'],
            user_vote=ctx['user_vote'],
            statistics=ctx['statistics']
        )
    except ValueError as ve:
        logger.error(f"Election not found: {ve}")
        flash('Election not found.', 'danger')
        return redirect(url_for('elections'))
    except Exception as e:
        logger.exception(f"Election detail error: {e}")
        flash(f'Error loading election details: {e}', 'danger')
        return redirect(url_for('elections'))

@app.route('/vote/<int:election_id>', methods=['POST'])
@voter_required
def cast_vote(election_id):
    """Cast a vote."""
    try:
        user = session['user_data']
        user_id = user['user_id']
        candidate_id = request.form.get('candidate_id')
        if not candidate_id:
            flash('Please select a candidate.', 'danger')
            return redirect(url_for('election_detail', election_id=election_id))

        result = voting_manager.cast_vote(
            voter_id=user_id,
            election_id=election_id,
            candidate_id=int(candidate_id),
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent')
        )

        if result:
            session['last_vote'] = {
                'election_id': election_id,
                'confirmation_token': result['confirmation_token'],
                'cast_at': result['cast_at'].isoformat() if hasattr(result['cast_at'], 'isoformat')
                else str(result['cast_at'])
            }
            flash(f"Vote cast successfully! Confirmation token: {result['confirmation_token']}", 'success')
            return redirect(url_for('vote_confirmation', token=result['confirmation_token']))
        else:
            flash('Failed to cast vote. You may have already voted or the election is not active.', 'danger')
            return redirect(url_for('election_detail', election_id=election_id))
    except Exception as e:
        logger.exception(f"Vote casting error: {e}")
        flash('Error casting vote. Please try again.', 'danger')
        return redirect(url_for('election_detail', election_id=election_id))

@app.route('/vote/confirmation/<token>')
@voter_required
def vote_confirmation(token):
    """Display vote confirmation & minimal associated info."""
    try:
        verification = voting_manager.verify_vote(token)
        if not verification:
            flash('Invalid or expired confirmation token.', 'danger')
            return redirect(url_for('dashboard'))

        vote_rows = select_records(
            'votes',
            where_clause='confirmation_token = %s',
            where_params=[token],
            limit=1
        )
        candidate_system_id = None
        if vote_rows:
            try:
                decrypted = voting_manager.cipher.decrypt(vote_rows[0]['encrypted_vote'])
                vote_data = json.loads(decrypted.decode())
                cand_id = vote_data.get('candidate_id')
                cand_query = """
                    SELECT u.system_id, u.email
                    FROM candidates c
                    JOIN users u ON c.user_id = u.id
                    WHERE c.id = %s
                """
                cand = get_db().execute_query(cand_query, [cand_id], fetch_all=True)
                if cand:
                    candidate_system_id = cand[0]['system_id']
                    candidate_email = cand[0]['email']
                else:
                    candidate_email = None
            except Exception as ce:
                logger.exception(f"Error decrypting vote for confirmation: {ce}")
                candidate_email = None
        else:
            candidate_email = None

        return render_template(
            'vote_confirmation.html',
            verification=verification,
            token=token,
            candidate_system_id=candidate_system_id,
            candidate_email=candidate_email
        )
    except Exception as e:
        logger.exception(f"Vote confirmation error: {e}")
        flash('Error verifying vote.', 'danger')
        return redirect(url_for('dashboard'))

@app.route('/vote/token/<token>')
@voter_required
def view_token(token):
    """Re-display a confirmation token page (bookmarkable)."""
    return vote_confirmation(token)

# ---------------- JSON/Lightweight API Endpoints ---------------- #

@app.route('/api/election/<int:election_id>/status')
@voter_required
def api_election_status(election_id):
    """Return election status & user vote flag."""
    try:
        elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
        if not elections:
            return jsonify({'error': 'Election not found'}), 404
        election = elections[0]
        now = datetime.now()
        start = election.get('start_date')
        end = election.get('end_date')
        try:
            if isinstance(start, str):
                start = datetime.fromisoformat(start)
        except Exception:
            start = None
        try:
            if isinstance(end, str):
                end = datetime.fromisoformat(end)
        except Exception:
            end = None
        is_active = (
            election['status'] == 'active' and
            start is not None and end is not None and
            start <= now <= end
        )
        user_id = session['user_data']['user_id']
        has_voted = voting_manager.has_voted(user_id, election_id)
        user_vote = get_user_vote_record(user_id, election_id) if has_voted else None
        return jsonify({
            'id': election['id'],
            'title': election['title'],
            'status': election['status'],
            'is_active': is_active,
            'has_voted': has_voted,
            'user_vote': {
                'confirmation_token': user_vote['confirmation_token'],
                'cast_at': user_vote['cast_at'].isoformat()
                if user_vote and hasattr(user_vote['cast_at'], 'isoformat')
                else (user_vote['cast_at'] if user_vote else None)
            } if user_vote else None,
            'start_date': start.isoformat() if start else None,
            'end_date': end.isoformat() if end else None
        })
    except Exception as e:
        logger.exception(f"API election status error: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/api/vote/<token>')
@voter_required
def api_vote(token):
    """Return verification details for a vote token."""
    try:
        verification = voting_manager.verify_vote(token)
        if not verification:
            return jsonify({'error': 'Invalid token'}), 404
        return jsonify({
            'confirmation_token': verification['confirmation_token'],
            'election_id': verification['election_id'],
            'cast_at': verification['cast_at'].isoformat()
            if hasattr(verification['cast_at'], 'isoformat')
            else str(verification['cast_at']),
            'verified': verification['verified']
        })
    except Exception as e:
        logger.exception(f"API vote verification error: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/api/election/<int:election_id>/preview')
@voter_required
def api_election_preview(election_id):
    """
    Lightweight public preview for a completed election:
    returns aggregate turnout only (no per-candidate results).
    """
    try:
        elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
        if not elections:
            return jsonify({'error': 'Election not found'}), 404
        election = elections[0]
        if election['status'] != 'completed':
            return jsonify({'error': 'Election not completed'}), 400
        stats = voting_manager.get_vote_statistics(election_id)
        return jsonify(stats or {})
    except Exception as e:
        logger.exception(f"API preview error: {e}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/profile')
@voter_required
def profile():
    """Voter profile page."""
    try:
        user_data = session['user_data']
        details = AuthenticationManager.get_user_by_id(user_data['user_id'])
        return render_template('profile.html', user_details=details, voting_history=[])
    except Exception as e:
        logger.exception(f"Profile page error: {e}")
        flash('Error loading profile.', 'danger')
        return redirect(url_for('dashboard'))

# ---------------- Error Handlers ---------------- #

@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"Internal server error: {error}")
    return render_template('500.html'), 500

# ---------------- Template Filters ---------------- #

@app.template_filter('datetime')
def datetime_filter(value, fmt='%Y-%m-%d %H:%M'):
    if value is None:
        return 'N/A'
    if isinstance(value, str):
        return value
    return value.strftime(fmt)

@app.template_filter('date')
def date_filter(value):
    return datetime_filter(value, '%Y-%m-%d')

@app.template_filter('time')
def time_filter(value):
    return datetime_filter(value, '%H:%M')

# ---------------- Context Processor ---------------- #

@app.context_processor
def inject_user():
    return dict(
        current_user=session.get('user_data'),
        is_authenticated=bool(session.get('jwt_token'))
    )

# ---------------- Entrypoint ---------------- #

if __name__ == '__main__':
    if not os.path.exists('.env'):
        print("WARNING: .env file not found. Please configure your environment.")

    debug_mode = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    port = int(os.getenv('FLASK_PORT', 5000))

    print(f"Starting MSU Voting System Web Portal on port {port}")
    print(f"Access the application at: http://localhost:{port}")

    app.run(debug=debug_mode, port=port, host='0.0.0.0')