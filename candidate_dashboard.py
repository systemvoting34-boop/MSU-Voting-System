"""
Candidate dashboard for MSU Voting System.
Allows candidates to submit manifestos, view their application status, and see engagement statistics.
"""

import sys
import os
from datetime import datetime
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QTabWidget, QTableWidget, QTableWidgetItem, QPushButton,
                             QLabel, QLineEdit, QTextEdit, QComboBox, QGroupBox,
                             QFormLayout, QMessageBox, QHeaderView, QFrame,
                             QScrollArea, QGridLayout, QProgressBar, QFileDialog, QDialog)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QPixmap, QIcon
import logging
from db import get_db, insert_record, select_records, update_record
from audit import audit_logger

# Defer charts import until render time to avoid early backend initialization conflicts
def _import_chart_builders():
    try:
        from charts import (
            build_line_percentage_figure,
            build_bar_results_figure,
            build_pie_results_figure
        )
        return build_line_percentage_figure, build_bar_results_figure, build_pie_results_figure
    except ModuleNotFoundError:
        import importlib.util, os, sys as _sys
        charts_path = os.path.join(os.path.dirname(__file__), 'charts.py')
        if os.path.exists(charts_path):
            spec = importlib.util.spec_from_file_location('charts', charts_path)
            charts = importlib.util.module_from_spec(spec)
            _sys.modules['charts'] = charts
            spec.loader.exec_module(charts)
            from charts import (
                build_line_percentage_figure,
                build_bar_results_figure,
                build_pie_results_figure
            )
            return build_line_percentage_figure, build_bar_results_figure, build_pie_results_figure
        raise
from votes import voting_manager

logger = logging.getLogger(__name__)


class ElectionApplicationDialog(QDialog):
    """Dialog for candidate to apply for an election."""

    def __init__(self, parent=None, elections=None):
        super().__init__(parent)
        self.setWindowTitle("Apply for Election")
        self.setModal(True)
        self.setMinimumWidth(400)
        self.elections = elections or []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.election_combo = QComboBox()
        for e in self.elections:
            self.election_combo.addItem(
                f"{e['title']} ({e['start_date'].strftime('%Y-%m-%d')} - {e['end_date'].strftime('%Y-%m-%d')})",
                e['id']
            )

        form.addRow("Choose Election:", self.election_combo)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        apply_btn = QPushButton("Apply")
        apply_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(apply_btn)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def get_selected_election_id(self):
        return self.election_combo.currentData()


class CandidateDashboard(QMainWindow):
    """Main candidate dashboard window."""

    def __init__(self, user_data):
        super().__init__()
        self.user_data = user_data
        self.db = get_db()
        self.current_photo_path = None
        self.init_ui()
        self.setup_styles()
        self.load_initial_data()

        # Setup auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start(30000)  # Refresh every 30 seconds

    def init_ui(self):
        """Initialize the user interface."""
        self.setWindowTitle(f"MSU Voting System - Candidate Dashboard ({self.user_data['system_id']})")
        self.setGeometry(100, 100, 1000, 700)

        # Create central widget with tab layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(10, 10, 10, 10)

        # Create header
        self.create_header(layout)

        # Create tab widget
        self.tab_widget = QTabWidget()
        self.tab_widget.setObjectName("mainTabs")

        # Create tabs
        self.create_overview_tab()
        self.create_applications_tab()
        self.create_manifesto_tab()
        self.create_statistics_tab()

        layout.addWidget(self.tab_widget)

    def create_header(self, parent_layout):
        """Create the header section."""
        header_frame = QFrame()
        header_frame.setObjectName("headerFrame")
        header_frame.setFixedHeight(80)

        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(20, 10, 20, 10)

        # Title section
        title_layout = QVBoxLayout()
        title_label = QLabel("Candidate Dashboard")
        title_label.setObjectName("titleLabel")
        title_label.setFont(QFont("Arial", 18, QFont.Bold))

        welcome_label = QLabel(f"Welcome, {self.user_data['system_id']}")
        welcome_label.setObjectName("welcomeLabel")
        welcome_label.setFont(QFont("Arial", 11))

        title_layout.addWidget(title_label)
        title_layout.addWidget(welcome_label)

        # Status section
        status_layout = QVBoxLayout()
        self.status_label = QLabel("Status: Active")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setAlignment(Qt.AlignRight)

        self.last_update_label = QLabel(f"Last Update: {datetime.now().strftime('%H:%M:%S')}")
        self.last_update_label.setObjectName("updateLabel")
        self.last_update_label.setAlignment(Qt.AlignRight)

        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.last_update_label)

        # Logout button
        self.logout_button = QPushButton("Logout")
        self.logout_button.setObjectName("logoutButton")
        self.logout_button.clicked.connect(self.logout)

        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        header_layout.addLayout(status_layout)
        header_layout.addWidget(self.logout_button)

        parent_layout.addWidget(header_frame)

    def create_overview_tab(self):
        """Create the overview tab."""
        overview_widget = QWidget()
        layout = QVBoxLayout(overview_widget)
        layout.setSpacing(20)

        # Profile section
        profile_frame = QGroupBox("Profile Information")
        profile_layout = QFormLayout(profile_frame)

        # Display user information
        profile_layout.addRow("System ID:", QLabel(self.user_data['system_id']))
        profile_layout.addRow("Email:", QLabel(self.user_data.get('email', 'Not provided')))
        profile_layout.addRow("Role:", QLabel(self.user_data['role'].title()))
        profile_layout.addRow("Account Status:",
                              QLabel("Active" if self.user_data.get('is_active', True) else "Inactive"))

        layout.addWidget(profile_frame)

        # Quick stats section
        stats_frame = QGroupBox("Quick Statistics")
        stats_layout = QGridLayout(stats_frame)

        self.create_stat_widget(stats_layout, "Active Applications", "0", 0, 0)
        self.create_stat_widget(stats_layout, "Approved Applications", "0", 0, 1)
        self.create_stat_widget(stats_layout, "Pending Applications", "0", 0, 2)
        self.create_stat_widget(stats_layout, "Total Votes Received", "0", 1, 0)
        self.create_stat_widget(stats_layout, "Elections Participated", "0", 1, 1)
        self.create_stat_widget(stats_layout, "Profile Completeness", "0%", 1, 2)

        layout.addWidget(stats_frame)

        # Recent activity section
        activity_frame = QGroupBox("Recent Activity")
        activity_layout = QVBoxLayout(activity_frame)

        self.activity_table = QTableWidget()
        self.activity_table.setColumnCount(3)
        self.activity_table.setHorizontalHeaderLabels(["Date", "Action", "Details"])
        self.activity_table.horizontalHeader().setStretchLastSection(True)
        self.activity_table.setAlternatingRowColors(True)
        self.activity_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.activity_table.setMaximumHeight(200)

        activity_layout.addWidget(self.activity_table)
        layout.addWidget(activity_frame)

        # Quick actions section
        actions_frame = QGroupBox("Quick Actions")
        actions_layout = QHBoxLayout(actions_frame)

        apply_election_btn = QPushButton("Apply for Election")
        apply_election_btn.clicked.connect(self.apply_for_election)

        update_manifesto_btn = QPushButton("Update Manifesto")
        update_manifesto_btn.clicked.connect(lambda: self.tab_widget.setCurrentIndex(2))

        view_stats_btn = QPushButton("View Statistics")
        view_stats_btn.clicked.connect(lambda: self.tab_widget.setCurrentIndex(3))

        actions_layout.addWidget(apply_election_btn)
        actions_layout.addWidget(update_manifesto_btn)
        actions_layout.addWidget(view_stats_btn)
        actions_layout.addStretch()

        layout.addWidget(actions_frame)

        self.tab_widget.addTab(overview_widget, "Overview")

    def create_stat_widget(self, layout, title, value, row, col):
        """Create a statistics widget."""
        frame = QFrame()
        frame.setObjectName("statFrame")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setAlignment(Qt.AlignCenter)

        value_label = QLabel(value)
        value_label.setObjectName("statValue")
        value_label.setAlignment(Qt.AlignCenter)
        value_label.setFont(QFont("Arial", 16, QFont.Bold))

        title_label = QLabel(title)
        title_label.setObjectName("statTitle")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("Arial", 10))

        frame_layout.addWidget(value_label)
        frame_layout.addWidget(title_label)

        layout.addWidget(frame, row, col)

        # Store reference for updates
        if not hasattr(self, 'stat_widgets'):
            self.stat_widgets = {}
        self.stat_widgets[title] = value_label

    def create_applications_tab(self):
        """Create the applications management tab."""
        applications_widget = QWidget()
        layout = QVBoxLayout(applications_widget)

        # Controls section
        controls_frame = QFrame()
        controls_layout = QHBoxLayout(controls_frame)

        self.apply_button = QPushButton("Apply for Election")
        self.apply_button.clicked.connect(self.apply_for_election)

        self.withdraw_button = QPushButton("Withdraw Application")
        self.withdraw_button.clicked.connect(self.withdraw_application)
        self.withdraw_button.setEnabled(False)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_applications)

        # Filter controls
        filter_label = QLabel("Filter by Status:")
        self.status_filter = QComboBox()
        self.status_filter.addItems(["All", "pending", "approved", "rejected"])
        self.status_filter.currentTextChanged.connect(self.filter_applications)

        controls_layout.addWidget(self.apply_button)
        controls_layout.addWidget(self.withdraw_button)
        controls_layout.addStretch()
        controls_layout.addWidget(filter_label)
        controls_layout.addWidget(self.status_filter)
        controls_layout.addWidget(refresh_btn)

        layout.addWidget(controls_frame)

        # Applications table
        self.applications_table = QTableWidget()
        self.applications_table.setColumnCount(6)
        self.applications_table.setHorizontalHeaderLabels([
            "Election", "Status", "Applied Date", "Approved By", "Approval Date", "Notes"
        ])
        self.applications_table.horizontalHeader().setStretchLastSection(True)
        self.applications_table.setAlternatingRowColors(True)
        self.applications_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.applications_table.itemSelectionChanged.connect(self.on_application_selection_changed)

        layout.addWidget(self.applications_table)

        self.tab_widget.addTab(applications_widget, "Applications")

    def create_manifesto_tab(self):
        """Create the manifesto editing tab."""
        manifesto_widget = QWidget()
        layout = QVBoxLayout(manifesto_widget)

        # Instructions
        instructions_frame = QGroupBox("Instructions")
        instructions_layout = QVBoxLayout(instructions_frame)

        instructions_text = QLabel(
            "Use this section to create and update your manifesto. Your manifesto will be "
            "visible to voters once your application is approved by the administration. "
            "Please ensure your content is professional and follows university guidelines."
        )
        instructions_text.setWordWrap(True)
        instructions_text.setObjectName("instructionsLabel")

        instructions_layout.addWidget(instructions_text)
        layout.addWidget(instructions_frame)

        # Photo section
        photo_frame = QGroupBox("Candidate Photo")
        photo_layout = QHBoxLayout(photo_frame)

        # Photo display
        self.photo_label = QLabel("No photo uploaded")
        self.photo_label.setObjectName("photoLabel")
        self.photo_label.setFixedSize(150, 150)
        self.photo_label.setAlignment(Qt.AlignCenter)
        self.photo_label.setStyleSheet("""
            QLabel {
                border: 2px dashed #ccc;
                border-radius: 8px;
                background-color: #f8f9fa;
            }
        """)

        # Photo controls
        photo_controls_layout = QVBoxLayout()

        self.upload_photo_btn = QPushButton("Upload Photo")
        self.upload_photo_btn.clicked.connect(self.upload_photo)

        self.remove_photo_btn = QPushButton("Remove Photo")
        self.remove_photo_btn.clicked.connect(self.remove_photo)
        self.remove_photo_btn.setEnabled(False)

        photo_info_label = QLabel(
            "Upload a professional headshot photo.\n"
            "Accepted formats: JPG, PNG\n"
            "Maximum size: 2MB\n"
            "Recommended: 300x300 pixels"
        )
        photo_info_label.setObjectName("photoInfoLabel")

        photo_controls_layout.addWidget(self.upload_photo_btn)
        photo_controls_layout.addWidget(self.remove_photo_btn)
        photo_controls_layout.addWidget(photo_info_label)
        photo_controls_layout.addStretch()

        photo_layout.addWidget(self.photo_label)
        photo_layout.addLayout(photo_controls_layout)
        photo_layout.addStretch()

        layout.addWidget(photo_frame)

        # Manifesto editor section
        manifesto_frame = QGroupBox("Manifesto Content")
        manifesto_layout = QVBoxLayout(manifesto_frame)

        # Character counter
        self.char_counter_label = QLabel("0 / 2000 characters")
        self.char_counter_label.setObjectName("charCounterLabel")
        self.char_counter_label.setAlignment(Qt.AlignRight)

        # Text editor
        self.manifesto_text = QTextEdit()
        self.manifesto_text.setObjectName("manifestoText")
        self.manifesto_text.setPlaceholderText(
            "Write your manifesto here...\n\n"
            "Include your vision, goals, and what you plan to achieve if elected. "
            "Be specific about your policies and how you plan to represent students."
        )
        self.manifesto_text.textChanged.connect(self.update_character_count)

        manifesto_layout.addWidget(self.char_counter_label)
        manifesto_layout.addWidget(self.manifesto_text)

        layout.addWidget(manifesto_frame)

        # Save controls
        save_frame = QFrame()
        save_layout = QHBoxLayout(save_frame)

        self.save_draft_btn = QPushButton("Save as Draft")
        self.save_draft_btn.clicked.connect(self.save_manifesto_draft)

        self.save_final_btn = QPushButton("Save and Submit")
        self.save_final_btn.clicked.connect(self.save_manifesto_final)

        self.load_manifesto_btn = QPushButton("Load Existing")
        self.load_manifesto_btn.clicked.connect(self.load_existing_manifesto)

        save_layout.addWidget(self.load_manifesto_btn)
        save_layout.addStretch()
        save_layout.addWidget(self.save_draft_btn)
        save_layout.addWidget(self.save_final_btn)

        layout.addWidget(save_frame)

        self.tab_widget.addTab(manifesto_widget, "Manifesto")

    def create_statistics_tab(self):
        """Create the statistics tab."""
        statistics_widget = QWidget()
        layout = QVBoxLayout(statistics_widget)

        # Election selection
        selection_frame = QFrame()
        selection_layout = QHBoxLayout(selection_frame)

        election_label = QLabel("Select Election:")
        self.stats_election_combo = QComboBox()
        self.stats_election_combo.currentTextChanged.connect(self.load_election_statistics)

        refresh_stats_btn = QPushButton("Refresh")
        refresh_stats_btn.clicked.connect(self.load_statistics_elections)

        selection_layout.addWidget(election_label)
        selection_layout.addWidget(self.stats_election_combo)
        selection_layout.addStretch()
        selection_layout.addWidget(refresh_stats_btn)

        layout.addWidget(selection_frame)

        # Statistics display
        self.stats_scroll_area = QScrollArea()
        self.stats_widget = QWidget()
        self.stats_layout = QVBoxLayout(self.stats_widget)

        # Summary and charts groups
        self.summary_group = QGroupBox("Summary Report")
        self.summary_layout = QVBoxLayout(self.summary_group)
        self.stats_layout.addWidget(self.summary_group)

        self.bar_group = QGroupBox("Final Results (Bar)")
        self.bar_layout = QVBoxLayout(self.bar_group)
        self.stats_layout.addWidget(self.bar_group)

        self.pie_group = QGroupBox("Final Results (Pie)")
        self.pie_layout = QVBoxLayout(self.pie_group)
        self.stats_layout.addWidget(self.pie_group)

        self.line_group = QGroupBox("Cumulative Percentage Over Time")
        self.line_layout = QVBoxLayout(self.line_group)
        self.stats_layout.addWidget(self.line_group)

        self.stats_layout.addStretch()

        self.stats_scroll_area.setWidget(self.stats_widget)
        self.stats_scroll_area.setWidgetResizable(True)

        # Default message
        default_label = QLabel("Select an election to view statistics")
        default_label.setAlignment(Qt.AlignCenter)
        default_label.setObjectName("defaultStatsLabel")
        self.stats_layout.addWidget(default_label)

        layout.addWidget(self.stats_scroll_area)

        self.tab_widget.addTab(statistics_widget, "Statistics")

    def setup_styles(self):
        """Setup visual styles for the dashboard."""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f8f9fa;
            }

            #headerFrame {
                background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                           stop: 0 #ffffff, stop: 1 #f8f9fa);
                border-bottom: 2px solid #dee2e6;
            }

            #titleLabel {
                color: #2c3e50;
            }

            #welcomeLabel, #statusLabel, #updateLabel {
                color: #6c757d;
            }

            #logoutButton {
                background-color: #dc3545;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }

            #logoutButton:hover {
                background-color: #c82333;
            }

            #mainTabs::pane {
                border: 1px solid #dee2e6;
                background-color: white;
            }

            #mainTabs QTabBar::tab {
                background: #e9ecef;
                border: 1px solid #dee2e6;
                border-bottom: none;
                padding: 8px 20px;
                margin-right: 2px;
            }

            #mainTabs QTabBar::tab:selected {
                background: white;
                border-bottom: 1px solid white;
            }

            #mainTabs QTabBar::tab:hover {
                background: #f8f9fa;
            }

            #statFrame {
                background: white;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                padding: 15px;
                margin: 5px;
            }

            #statTitle {
                color: #6c757d;
            }

            #statValue {
                color: #2c3e50;
            }

            #instructionsLabel {
                color: #6c757d;
                font-style: italic;
                padding: 10px;
                background-color: #f8f9fa;
                border-radius: 5px;
            }

            #photoInfoLabel {
                color: #6c757d;
                font-size: 10px;
            }

            #charCounterLabel {
                color: #6c757d;
                font-size: 10px;
                margin-bottom: 5px;
            }

            #manifestoText {
                border: 1px solid #dee2e6;
                border-radius: 5px;
                padding: 10px;
                font-family: Arial;
                font-size: 12px;
                min-height: 200px;
            }

            #defaultStatsLabel {
                color: #6c757d;
                font-size: 14px;
                margin: 50px;
            }

            QGroupBox {
                font-weight: bold;
                border: 2px solid #dee2e6;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 15px;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 10px 0 10px;
            }

            QPushButton {
                background-color: #007bff;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #0056b3;
            }

            QPushButton:disabled {
                background-color: #6c757d;
            }

            QTableWidget {
                gridline-color: #dee2e6;
                background-color: white;
                alternate-background-color: #f8f9fa;
            }

            QTableWidget::item:selected {
                background-color: #007bff;
                color: white;
            }

            QHeaderView::section {
                background-color: #e9ecef;
                border: 1px solid #dee2e6;
                padding: 8px;
                font-weight: bold;
            }
        """)

    def load_initial_data(self):
        """Load initial data for all tabs."""
        self.load_overview_data()
        self.load_applications()
        self.load_existing_manifesto()
        self.load_statistics_elections()

    def load_overview_data(self):
        """Load data for the overview tab."""
        try:
            # Get candidate statistics
            user_id = self.user_data['id']

            # Count applications by status
            active_apps = len(select_records('candidates',
                                             where_clause='user_id = %s AND approval_status = %s',
                                             where_params=[user_id, 'approved']))

            approved_apps = len(select_records('candidates',
                                               where_clause='user_id = %s AND approval_status = %s',
                                               where_params=[user_id, 'approved']))

            pending_apps = len(select_records('candidates',
                                              where_clause='user_id = %s AND approval_status = %s',
                                              where_params=[user_id, 'pending']))

            total_elections = len(select_records('candidates',
                                                 where_clause='user_id = %s',
                                                 where_params=[user_id]))

            # Calculate profile completeness
            completeness = self.calculate_profile_completeness()

            # Update stat widgets
            if hasattr(self, 'stat_widgets'):
                self.stat_widgets["Active Applications"].setText(str(active_apps))
                self.stat_widgets["Approved Applications"].setText(str(approved_apps))
                self.stat_widgets["Pending Applications"].setText(str(pending_apps))
                self.stat_widgets["Total Votes Received"].setText("N/A")  # Would need vote results
                self.stat_widgets["Elections Participated"].setText(str(total_elections))
                self.stat_widgets["Profile Completeness"].setText(f"{completeness}%")

            # Load recent activity
            self.load_recent_activity()

        except Exception as e:
            logger.error(f"Error loading overview data: {e}")

    def calculate_profile_completeness(self):
        """Calculate profile completeness percentage."""
        score = 0
        total_fields = 4

        # Check email
        if self.user_data.get('email'):
            score += 1

        # Check if has any applications
        user_id = self.user_data['id']
        applications = select_records('candidates',
                                      where_clause='user_id = %s',
                                      where_params=[user_id])
        if applications:
            score += 1

        # Check if has manifesto
        has_manifesto = any(app.get('manifesto') for app in applications)
        if has_manifesto:
            score += 1

        # Check if has photo
        has_photo = any(app.get('photo_path') for app in applications)
        if has_photo:
            score += 1

        return int((score / total_fields) * 100)

    def load_recent_activity(self):
        """Load recent activity for the overview tab."""
        try:
            from audit import AuditLogger
            recent_logs = AuditLogger.get_user_activity(self.user_data['id'], days=7)

            # Filter to show only relevant actions
            relevant_actions = [
                'CANDIDATE_APPLICATION_SUBMITTED',
                'LOGIN_SUCCESS',
                'PASSWORD_CHANGED'
            ]

            filtered_logs = [log for log in recent_logs if log['action'] in relevant_actions][:5]

            self.activity_table.setRowCount(len(filtered_logs))

            for row, log in enumerate(filtered_logs):
                date_str = log['timestamp'].strftime('%Y-%m-%d') if log['timestamp'] else 'N/A'
                action_str = self.format_action_name(log['action'])
                details_str = self.format_action_details(log['action'], log.get('details', ''))

                self.activity_table.setItem(row, 0, QTableWidgetItem(date_str))
                self.activity_table.setItem(row, 1, QTableWidgetItem(action_str))
                self.activity_table.setItem(row, 2, QTableWidgetItem(details_str))

        except Exception as e:
            logger.error(f"Error loading recent activity: {e}")

    def format_action_name(self, action):
        """Format action name for display."""
        action_names = {
            'CANDIDATE_APPLICATION_SUBMITTED': 'Applied for Election',
            'LOGIN_SUCCESS': 'Logged In',
            'PASSWORD_CHANGED': 'Changed Password'
        }
        return action_names.get(action, action)

    def format_action_details(self, action, details):
        """Format action details for display."""
        if action == 'CANDIDATE_APPLICATION_SUBMITTED':
            return "Application submitted for review"
        elif action == 'LOGIN_SUCCESS':
            return "Successfully logged into the system"
        elif action == 'PASSWORD_CHANGED':
            return "Account password updated"
        return details

    def load_applications(self):
        """Load candidate applications."""
        try:
            user_id = self.user_data['id']
            status_filter = self.status_filter.currentText()

            query = """
                    SELECT c.*, e.title as election_title, a.system_id as approver_id
                    FROM candidates c
                             JOIN elections e ON c.election_id = e.id
                             LEFT JOIN users a ON c.approved_by = a.id
                    WHERE c.user_id = %s \
                    """

            params = [user_id]

            if status_filter != "All":
                query += " AND c.approval_status = %s"
                params.append(status_filter)

            query += " ORDER BY c.created_at DESC"

            applications = self.db.execute_query(query, params, fetch_all=True)

            self.applications_table.setRowCount(len(applications))

            for row, app in enumerate(applications):
                election_title = app['election_title']
                status = app['approval_status']
                applied_date = app['created_at'].strftime('%Y-%m-%d') if app['created_at'] else 'N/A'
                approver = app['approver_id'] or 'Pending'
                approval_date = app['approved_at'].strftime('%Y-%m-%d') if app['approved_at'] else 'N/A'
                notes = "Application under review" if status == 'pending' else f"Status: {status}"

                self.applications_table.setItem(row, 0, QTableWidgetItem(election_title))
                self.applications_table.setItem(row, 1, QTableWidgetItem(status.title()))
                self.applications_table.setItem(row, 2, QTableWidgetItem(applied_date))
                self.applications_table.setItem(row, 3, QTableWidgetItem(approver))
                self.applications_table.setItem(row, 4, QTableWidgetItem(approval_date))
                self.applications_table.setItem(row, 5, QTableWidgetItem(notes))

        except Exception as e:
            logger.error(f"Error loading applications: {e}")

    def load_existing_manifesto(self):
        """Load existing manifesto content."""
        try:
            user_id = self.user_data['id']

            # Get the most recent candidate application
            applications = select_records('candidates',
                                          where_clause='user_id = %s',
                                          where_params=[user_id],
                                          order_by='created_at DESC',
                                          limit=1)

            if applications:
                app = applications[0]
                if app['manifesto']:
                    self.manifesto_text.setPlainText(app['manifesto'])
                    self.update_character_count()

                if app['photo_path']:
                    self.load_photo(app['photo_path'])

        except Exception as e:
            logger.error(f"Error loading existing manifesto: {e}")

    def load_statistics_elections(self):
        """Load elections for statistics tab."""
        try:
            user_id = self.user_data['id']

            # Get elections where this user is a candidate
            query = """
                    SELECT DISTINCT e.id, e.title, e.status, e.created_at, c.approval_status
                    FROM elections e
                    JOIN candidates c ON e.id = c.election_id
                    WHERE c.user_id = %s
                    ORDER BY e.created_at DESC \
                    """

            elections = self.db.execute_query(query, [user_id], fetch_all=True)

            self.stats_election_combo.clear()
            self.stats_election_combo.addItem("Select an election...", None)

            for election in elections:
                status_text = f"({election['status']}, {election['approval_status']})"
                self.stats_election_combo.addItem(
                    f"{election['title']} {status_text}",
                    election['id']
                )

        except Exception as e:
            logger.error(f"Error loading statistics elections: {e}")

    def update_character_count(self):
        """Update character count for manifesto."""
        text = self.manifesto_text.toPlainText()
        char_count = len(text)
        max_chars = 2000

        self.char_counter_label.setText(f"{char_count} / {max_chars} characters")

        # Change color if approaching limit
        if char_count > max_chars * 0.9:
            self.char_counter_label.setStyleSheet("color: #dc3545;")  # Red
        elif char_count > max_chars * 0.7:
            self.char_counter_label.setStyleSheet("color: #ffc107;")  # Yellow
        else:
            self.char_counter_label.setStyleSheet("color: #6c757d;")  # Gray

    def upload_photo(self):
        """Upload candidate photo."""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "Select Candidate Photo",
                "",
                "Image Files (*.png *.jpg *.jpeg)"
            )

            if file_path:
                # Check file size (2MB limit)
                file_size = os.path.getsize(file_path)
                if file_size > 2 * 1024 * 1024:  # 2MB
                    self.show_message("Error", "Photo file size must be less than 2MB.")
                    return

                # Load and display photo
                self.load_photo(file_path)
                self.current_photo_path = file_path
                self.remove_photo_btn.setEnabled(True)

                self.show_message("Success", "Photo uploaded successfully. Remember to save your manifesto.")

        except Exception as e:
            logger.error(f"Error uploading photo: {e}")
            self.show_message("Error", "Failed to upload photo.")

    def load_photo(self, photo_path):
        """Load and display a photo."""
        try:
            if os.path.exists(photo_path):
                pixmap = QPixmap(photo_path)
                scaled_pixmap = pixmap.scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.photo_label.setPixmap(scaled_pixmap)
                self.photo_label.setText("")
                self.current_photo_path = photo_path
                self.remove_photo_btn.setEnabled(True)

        except Exception as e:
            logger.error(f"Error loading photo: {e}")

    def remove_photo(self):
        """Remove the current photo."""
        self.photo_label.clear()
        self.photo_label.setText("No photo uploaded")
        self.current_photo_path = None
        self.remove_photo_btn.setEnabled(False)

    def save_manifesto_draft(self):
        """Save manifesto as draft."""
        self.save_manifesto(is_draft=True)

    def save_manifesto_final(self):
        """Save and submit manifesto."""
        self.save_manifesto(is_draft=False)

    def save_manifesto(self, is_draft=True):
        """Save manifesto content."""
        try:
            manifesto_text = self.manifesto_text.toPlainText().strip()

            if not manifesto_text and not is_draft:
                self.show_message("Error", "Please enter your manifesto content before submitting.")
                return

            if len(manifesto_text) > 2000:
                self.show_message("Error", "Manifesto content exceeds 2000 character limit.")
                return

            user_id = self.user_data['id']

            # Get the most recent application to update
            applications = select_records('candidates',
                                          where_clause='user_id = %s',
                                          where_params=[user_id],
                                          order_by='created_at DESC',
                                          limit=1)

            if not applications:
                self.show_message("Error", "No candidate application found. Please apply for an election first.")
                return

            app = applications[0]

            # Prepare update data
            update_data = {
                'manifesto': manifesto_text,
                'updated_at': datetime.now()
            }

            # Handle photo if uploaded
            if self.current_photo_path:
                # In a real implementation, you would copy the file to a permanent location
                # For now, we'll just store the path
                update_data['photo_path'] = self.current_photo_path

            # Update the candidate record
            update_record('candidates', update_data, 'id = %s', [app['id']])

            # Log the action
            audit_logger.log_action(
                user_id=user_id,
                action="MANIFESTO_UPDATED" if is_draft else "MANIFESTO_SUBMITTED",
                resource_type='candidate',
                resource_id=app['id'],
                details={'is_draft': is_draft, 'char_count': len(manifesto_text)},
                ip_address="127.0.0.1",
                user_agent="MSU Desktop App"
            )

            action_text = "saved as draft" if is_draft else "saved and submitted"
            self.show_message("Success", f"Manifesto {action_text} successfully.")

            # Refresh data
            self.load_overview_data()
            self.load_applications()

        except Exception as e:
            logger.error(f"Error saving manifesto: {e}")
            self.show_message("Error", "Failed to save manifesto.")

    def apply_for_election(self):
        """Apply for an election."""
        try:
            user_id = self.user_data['id']
            # Get election IDs candidate already applied for
            applied_election_ids = [
                app['election_id']
                for app in select_records('candidates', where_clause='user_id = %s', where_params=[user_id])
            ]
            # Get active elections (date and status)
            active_elections = select_records(
                'elections',
                where_clause="status = %s AND start_date <= %s AND end_date >= %s",
                where_params=['active', datetime.now(), datetime.now()]
            )
            # Filter out elections already applied for
            available_elections = [e for e in active_elections if e['id'] not in applied_election_ids]
            if not available_elections:
                self.show_message("Info", "No active elections available for application.")
                return

            # Show dialog to select election
            dlg = ElectionApplicationDialog(self, elections=available_elections)
            if dlg.exec_():
                election_id = dlg.get_selected_election_id()
                # Insert application record
                try:
                    insert_record('candidates', {
                        'user_id': user_id,
                        'election_id': election_id,
                        'approval_status': 'pending',
                        'created_at': datetime.now()
                    })
                    audit_logger.log_candidate_application(user_id, election_id)
                    self.show_message("Success", "Application submitted for review.")
                    self.load_applications()  # Refresh applications tab
                    self.load_overview_data()  # Refresh stats
                except Exception as e:
                    self.show_message("Error", f"Failed to submit application: {e}")
        except Exception as e:
            logger.error(f"Error in apply_for_election: {e}")
            self.show_message("Error", f"Could not apply for election: {e}")

    def withdraw_application(self):
        """Withdraw an application."""
        try:
            selected = self.applications_table.selectionModel().selectedRows()
            if not selected:
                self.show_message("Error", "No application selected to withdraw.")
                return
            row = selected[0].row()
            election_title = self.applications_table.item(row, 0).text()
            status = self.applications_table.item(row, 1).text().lower()
            if status != "pending":
                self.show_message("Error", "Only pending applications can be withdrawn.")
                return
            user_id = self.user_data['id']
            # Find the candidate record
            query = """
                    SELECT c.id \
                    FROM candidates c \
                             JOIN elections e ON c.election_id = e.id
                    WHERE c.user_id = %s \
                      AND e.title = %s \
                      AND c.approval_status = %s
                    ORDER BY c.created_at DESC LIMIT 1 \
                    """
            result = self.db.execute_query(query, [user_id, election_title, 'pending'], fetch_all=True)
            if not result:
                self.show_message("Error", "Could not find application to withdraw.")
                return
            candidate_id = result[0]['id']
            # Delete the candidate application
            update_record('candidates', {'approval_status': 'withdrawn'}, 'id = %s', [candidate_id])
            audit_logger.log_action(
                user_id=user_id,
                action="APPLICATION_WITHDRAWN",
                resource_type='candidate',
                resource_id=candidate_id,
                details={'withdrawn_by': self.user_data['system_id']}
            )
            self.show_message("Success", "Application withdrawn successfully.")
            self.load_applications()
            self.load_overview_data()
        except Exception as e:
            logger.error(f"Error withdrawing application: {e}")
            self.show_message("Error", "Failed to withdraw application.")

    def load_election_statistics(self):
        """Load statistics for selected election."""
        election_id = self.stats_election_combo.currentData()
        # Clear previous charts
        self._clear_layout(self.summary_layout)
        self._clear_layout(self.bar_layout)
        self._clear_layout(self.pie_layout)
        self._clear_layout(self.line_layout)
        if not election_id:
            default_label = QLabel("Select an election to view statistics")
            default_label.setAlignment(Qt.AlignCenter)
            default_label.setObjectName("defaultStatsLabel")
            self.summary_layout.addWidget(default_label)
            return
        # Populate with real data
        results = voting_manager.get_election_results(election_id)
        stats = voting_manager.get_vote_statistics(election_id)
        ts = voting_manager.get_election_time_series(election_id, 'hour')

        self.summary_layout.addWidget(QLabel(
            f"Election: <b>{(results or {}).get('election_title','')}</b> | Total Votes: <b>{(results or {}).get('total_votes',0)}</b> | "
            f"Turnout: <b>{(stats or {}).get('turnout_percentage',0)}%</b>"
        ))

        build_line_percentage_figure, build_bar_results_figure, build_pie_results_figure = _import_chart_builders()
        bar_fig = build_bar_results_figure(results or {})
        self.bar_layout.addWidget(self._make_canvas(bar_fig))

        pie_fig = build_pie_results_figure(results or {})
        self.pie_layout.addWidget(self._make_canvas(pie_fig))

        line_fig = build_line_percentage_figure(ts or {'labels': [], 'series': []})
        self.line_layout.addWidget(self._make_canvas(line_fig))

    def _clear_layout(self, layout):
        if not layout:
            return
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)

    def _make_canvas(self, fig):
        from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
        return FigureCanvas(fig)

    def refresh_data(self):
        """Refresh all data."""
        current_tab = self.tab_widget.currentIndex()
        if current_tab == 0:  # Overview
            self.load_overview_data()
        elif current_tab == 1:  # Applications
            self.load_applications()
        elif current_tab == 2:  # Manifesto
            pass  # No refresh needed for manifesto tab
        elif current_tab == 3:  # Statistics
            self.load_statistics_elections()
        # Update timestamp
        self.last_update_label.setText(f"Last Update: {datetime.now().strftime('%H:%M:%S')}")

    def on_application_selection_changed(self):
        """Handle application table selection change."""
        has_selection = len(self.applications_table.selectedItems()) > 0
        self.withdraw_button.setEnabled(has_selection)

    def filter_applications(self):
        """Filter applications by status."""
        self.load_applications()

    def logout(self):
        """Handle logout."""
        reply = QMessageBox.question(
            self,
            "Logout",
            "Are you sure you want to logout?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            # Log logout
            audit_logger.log_logout(
                user_id=self.user_data['id'],
                system_id=self.user_data['system_id'],
                ip_address="127.0.0.1",
                user_agent="MSU Desktop App"
            )
            self.close()

    def show_message(self, title, message):
        """Show a message box."""
        QMessageBox.information(self, title, message)

    def closeEvent(self, event):
        """Handle window close event."""
        self.refresh_timer.stop()
        event.accept()


if __name__ == "__main__":
    from PyQt5.QtWidgets import QApplication

    app = QApplication(sys.argv)

    # Sample user data for testing
    user_data = {
        'id': 2,
        'system_id': 'R2024002B',
        'email': 'candidate@msu.edu',
        'role': 'candidate'
    }

    dashboard = CandidateDashboard(user_data)
    dashboard.show()

    sys.exit(app.exec_())

    from chatbot_widget import ChatbotWidget

    # To show chatbot in a dialog:
    chatbot = ChatbotWidget(user_context=current_user_data)
    chatbot.show()