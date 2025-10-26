# MSU Voting System

A comprehensive voting system designed for university elections with hybrid architecture:
- **Desktop App (PyQt5)** - Admin and Candidate interfaces
- **Web Portal (Flask)** - Voter interface
- **MySQL Database** - Secure data storage with encryption

## Features

- **Role-based access control** (Admin, Candidate, Voter)
- **Secure voting** with AES encryption
- **System ID authentication** (Format: R[year][4digits][letter])
- **Real-time election monitoring**
- **Audit logging** for all system actions
- **Mobile-friendly voter portal**

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure environment:
```bash
cp .env .env
# Edit .env with your database and security configurations
```

3. Set up MySQL database:
```bash
mysql -u root -p < database/schema.sql
```

4. Run desktop application:
```bash
python main.py
```

5. Run web portal:
```bash
python web_app.py
```

## Reports & Analytics

- Web (Reports): Navigate to Reports → select an election → view:
  - Line chart (cumulative percentage over time)
  - Bar chart (vote counts)
  - Pie chart (final percentage)
  - Export buttons: CSV/JSON
- Desktop Admin (Results tab): summary, bar, pie, and line charts; export to CSV/JSON.
- Desktop Candidate (Statistics tab): summary, bar, pie, and line charts (read-only).

## Environment (.env)

Key fields:
- DATABASE_HOST, DATABASE_PORT, DATABASE_NAME, DATABASE_USER, DATABASE_PASSWORD
- VOTE_ENCRYPTION_KEY
- JWT_SECRET_KEY
- FLASK_SECRET_KEY, FLASK_DEBUG, FLASK_PORT
- REPORTS_ADMIN_ONLY (true to restrict reports to admin)

## System Architecture

- **db.py** - Database connection and management
- **auth.py** - Authentication and System ID generation
- **main.py** - Desktop application launcher
- **admin_dashboard.py** - Admin interface
- **candidate_dashboard.py** - Candidate interface
- **votes.py** - Voting logic with encryption
- **audit.py** - System audit logging
- **web_app.py** - Flask web portal for voters

## Security Features

- Password hashing with bcrypt
- Vote encryption with AES-256
- SQL injection prevention
- Comprehensive audit logging
- Role-based access control

