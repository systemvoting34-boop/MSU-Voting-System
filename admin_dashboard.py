"""
Admin dashboard for MSU Voting System.
Provides comprehensive election management, user administration, and system monitoring.
"""

import sys
import os
import csv
import json
import subprocess
import logging
from datetime import datetime, timedelta
from io import StringIO

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QTableWidget, QTableWidgetItem, QPushButton,
    QLabel, QLineEdit, QTextEdit, QComboBox, QDateTimeEdit,
    QGroupBox, QFormLayout, QMessageBox, QHeaderView,
    QFrame, QScrollArea, QGridLayout, QFileDialog, QDialog,
    QCheckBox, QSpinBox, QProgressBar
)
from PyQt5.QtCore import Qt, QDateTime, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QPixmap, QIcon, QColor

from db import (
    get_db, insert_record, select_records, update_record,
    delete_record
)
from auth import AuthenticationManager
from audit import audit_logger
from votes import voting_manager
from chatbot_widget import ChatbotWidget  # <-- Chatbot Integration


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
        import importlib.util
        charts_path = os.path.join(os.path.dirname(__file__), 'charts.py')
        if os.path.exists(charts_path):
            spec = importlib.util.spec_from_file_location('charts', charts_path)
            charts = importlib.util.module_from_spec(spec)
            import sys as _sys
            _sys.modules['charts'] = charts
            spec.loader.exec_module(charts)
            from charts import (
                build_line_percentage_figure,
                build_bar_results_figure,
                build_pie_results_figure
            )
            return build_line_percentage_figure, build_bar_results_figure, build_pie_results_figure
        raise


logger = logging.getLogger(__name__)


# --------------------------- Dialog Classes ---------------------------

class ElectionDialog(QDialog):
    """Dialog for creating or editing an election."""

    def __init__(self, parent=None, mode="create", election=None):
        super().__init__(parent)
        self.mode = mode
        self.election = election
        self.setWindowTitle("Create Election" if mode == "create" else "Edit Election")
        self.setModal(True)
        self.setMinimumWidth(500)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.title_input = QLineEdit()
        self.desc_input = QTextEdit()
        self.status_combo = QComboBox()
        self.status_combo.addItems(["draft", "active", "completed", "cancelled"])

        self.start_dt = QDateTimeEdit()
        self.start_dt.setCalendarPopup(True)
        self.start_dt.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.end_dt = QDateTimeEdit()
        self.end_dt.setCalendarPopup(True)
        self.end_dt.setDisplayFormat("yyyy-MM-dd HH:mm")

        now = QDateTime.currentDateTime()
        self.start_dt.setDateTime(now)
        self.end_dt.setDateTime(now.addDays(7))

        if self.mode == "edit" and self.election:
            self.title_input.setText(self.election['title'])
            self.desc_input.setPlainText(self.election.get('description') or "")
            self.status_combo.setCurrentText(self.election['status'])
            if self.election.get('start_date'):
                self.start_dt.setDateTime(QDateTime.fromSecsSinceEpoch(
                    int(self.election['start_date'].timestamp())))
            if self.election.get('end_date'):
                self.end_dt.setDateTime(QDateTime.fromSecsSinceEpoch(
                    int(self.election['end_date'].timestamp())))

        form.addRow("Title:", self.title_input)
        form.addRow("Description:", self.desc_input)
        form.addRow("Status:", self.status_combo)
        form.addRow("Start Date:", self.start_dt)
        form.addRow("End Date:", self.end_dt)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        save_btn = QPushButton("Save")
        cancel_btn = QPushButton("Cancel")
        save_btn.clicked.connect(self._on_save)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(save_btn)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _on_save(self):
        title = self.title_input.text().strip()
        if not title:
            QMessageBox.warning(self, "Validation", "Title is required.")
            return
        if self.end_dt.dateTime() <= self.start_dt.dateTime():
            QMessageBox.warning(self, "Validation", "End date must be after start date.")
            return
        self.result_data = {
            'title': title,
            'description': self.desc_input.toPlainText().strip() or None,
            'status': self.status_combo.currentText(),
            'start_date': self.start_dt.dateTime().toPyDateTime(),
            'end_date': self.end_dt.dateTime().toPyDateTime(),
        }
        self.accept()


class UserDialog(QDialog):
    """Dialog for creating or editing a user."""

    SECURITY_QUESTIONS = [
        "What was the name of your first pet?",
        "What city were you born in?",
        "What was your mother's maiden name?",
        "What was the name of your first school?",
        "What is your favorite book?",
        "What was your childhood nickname?"
    ]

    def __init__(self, parent=None, mode="create", user=None):
        super().__init__(parent)
        self.mode = mode
        self.user = user
        self.setWindowTitle("Create User" if mode == "create" else "Edit User")
        self.setModal(True)
        self.setMinimumWidth(480)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.email_input = QLineEdit()
        self.role_combo = QComboBox()
        self.role_combo.addItems(["admin", "candidate", "voter"])
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.Password)
        self.confirm_pass_input = QLineEdit()
        self.confirm_pass_input.setEchoMode(QLineEdit.Password)

        self.sec_q_combo = QComboBox()
        self.sec_q_combo.addItems([""] + self.SECURITY_QUESTIONS)
        self.sec_ans_input = QLineEdit()

        if self.mode == "edit" and self.user:
            self.email_input.setText(self.user.get('email') or "")
            self.role_combo.setCurrentText(self.user.get('role'))
            # Hide password controls unless user wants to reset
            self.pass_input.setPlaceholderText("(Leave blank to keep current)")
            self.confirm_pass_input.setPlaceholderText("(Leave blank to keep current)")

        form.addRow("Email:", self.email_input)
        form.addRow("Role:", self.role_combo)

        if self.mode == "create" or self.user:  # Always show for create
            form.addRow("Password:", self.pass_input)
            form.addRow("Confirm Password:", self.confirm_pass_input)

        if self.mode == "create":
            form.addRow("Security Question:", self.sec_q_combo)
            form.addRow("Security Answer:", self.sec_ans_input)

        layout.addLayout(form)

        btn_row = QHBoxLayout()
        save_btn = QPushButton("Save")
        cancel_btn = QPushButton("Cancel")
        save_btn.clicked.connect(self._on_save)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addStretch()
        btn_row.addWidget(save_btn)
        btn_row.addWidget(cancel_btn)
        layout.addLayout(btn_row)

    def _on_save(self):
        email = self.email_input.text().strip()
        role = self.role_combo.currentText()

        if not email:
            QMessageBox.warning(self, "Validation", "Email is required.")
            return

        pwd = self.pass_input.text()
        conf = self.confirm_pass_input.text()
        if self.mode == "create":
            if not pwd or not conf:
                QMessageBox.warning(self, "Validation", "Password & confirmation required.")
                return
            if pwd != conf:
                QMessageBox.warning(self, "Validation", "Passwords do not match.")
                return
            if len(pwd) < 8:
                QMessageBox.warning(self, "Validation", "Password must be at least 8 characters.")
                return
            sec_q = self.sec_q_combo.currentText()
            sec_a = self.sec_ans_input.text().strip()
            if not sec_q or not sec_a:
                QMessageBox.warning(self, "Validation", "Security question & answer required.")
                return
        else:
            # Edit mode: password optional
            if pwd or conf:
                if pwd != conf:
                    QMessageBox.warning(self, "Validation", "Passwords do not match.")
                    return
                if len(pwd) < 8:
                    QMessageBox.warning(self, "Validation", "New password must be at least 8 characters.")

        self.result_data = {
            'email': email,
            'role': role,
            'password': pwd if pwd else None,
        }
        if self.mode == "create":
            self.result_data['security_question'] = sec_q
            self.result_data['security_answer'] = sec_a
        self.accept()


class ManifestoDialog(QDialog):
    """Read-only manifesto viewer with optional photo."""

    def __init__(self, parent=None, candidate=None):
        super().__init__(parent)
        self.candidate = candidate
        self.setWindowTitle("Candidate Manifesto")
        self.setModal(True)
        self.setMinimumWidth(600)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        if self.candidate:
            manifesto = self.candidate.get('manifesto') or "(No manifesto provided)"
            txt = QTextEdit()
            txt.setReadOnly(True)
            txt.setPlainText(manifesto)
            layout.addWidget(QLabel(f"Candidate: {self.candidate.get('system_id', 'N/A')}"))
            if self.candidate.get('photo_path') and os.path.exists(self.candidate['photo_path']):
                img_label = QLabel()
                pix = QPixmap(self.candidate['photo_path']).scaled(200, 200, Qt.KeepAspectRatio,
                                                                   Qt.SmoothTransformation)
                img_label.setPixmap(pix)
                layout.addWidget(img_label)
            layout.addWidget(txt)
        btn = QPushButton("Close")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn, alignment=Qt.AlignRight)


class ResultsDialog(QDialog):
    """Displays election results in a table."""

    def __init__(self, parent=None, results=None):
        super().__init__(parent)
        self.results = results
        self.setWindowTitle("Election Results")
        self.setModal(True)
        self.setMinimumWidth(600)
        self._build()

    def _build(self):
        layout = QVBoxLayout(self)
        if not self.results:
            layout.addWidget(QLabel("No results available."))
        else:
            layout.addWidget(QLabel(f"Election: {self.results['election_title']}"))
            table = QTableWidget()
            table.setColumnCount(4)
            table.setHorizontalHeaderLabels(["Candidate ID", "Candidate", "Votes", "Percentage"])
            table.horizontalHeader().setStretchLastSection(True)
            rows = len(self.results['candidates'])
            table.setRowCount(rows)
            for r, c in enumerate(self.results['candidates']):
                table.setItem(r, 0, QTableWidgetItem(str(c['candidate_id'])))
                table.setItem(r, 1, QTableWidgetItem(c['candidate_name']))
                table.setItem(r, 2, QTableWidgetItem(str(c['votes'])))
                table.setItem(r, 3, QTableWidgetItem(f"{c['percentage']}%"))
            layout.addWidget(table)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignRight)


# --------------------------- Main Admin Dashboard ---------------------------

class AdminDashboard(QMainWindow):
    """Main admin dashboard window."""

    def __init__(self, user_data):
        super().__init__()
        self.user_data = user_data
        self.db = get_db()
        self.init_ui()
        self.setup_styles()
        self.load_initial_data()

        # Auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start(30000)

    # ---------------- UI Construction ----------------

    def init_ui(self):
        self.setWindowTitle(f"MSU Voting System - Admin Dashboard ({self.user_data['system_id']})")
        self.setGeometry(100, 100, 1200, 800)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)

        self.create_header(layout)

        # Insert Chatbot button in header or as a toolbar/menu
        self.chatbot_button = QPushButton("Chatbot Assistant")
        self.chatbot_button.setObjectName("chatbotButton")
        self.chatbot_button.setToolTip("Get interactive help using the system")
        self.chatbot_button.setFixedHeight(40)
        self.chatbot_button.clicked.connect(self.show_chatbot)
        layout.addWidget(self.chatbot_button)

        self.tab_widget = QTabWidget(objectName="mainTabs")
        self.create_overview_tab()
        self.create_elections_tab()
        self.create_accounts_tab()
        self.create_candidates_tab()
        self.create_results_tab()
        self.create_audit_tab()
        layout.addWidget(self.tab_widget)

    def show_chatbot(self):
        """Show the chatbot assistant dialog."""
        chatbot = ChatbotWidget(user_context=self.user_data)
        chatbot.show()

    def create_header(self, parent_layout):
        header = QFrame(objectName="headerFrame")
        header.setFixedHeight(80)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 10, 20, 10)

        title_layout = QVBoxLayout()
        tlabel = QLabel("Admin Dashboard", objectName="titleLabel")
        tlabel.setFont(QFont("Arial", 18, QFont.Bold))
        wlabel = QLabel(f"Welcome, {self.user_data['system_id']}", objectName="welcomeLabel")
        wlabel.setFont(QFont("Arial", 11))
        title_layout.addWidget(tlabel)
        title_layout.addWidget(wlabel)

        status_layout = QVBoxLayout()
        self.status_label = QLabel("System Status: Online", objectName="statusLabel")
        self.last_update_label = QLabel(f"Last Update: {datetime.now().strftime('%H:%M:%S')}",
                                        objectName="updateLabel")
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.last_update_label)

        self.logout_button = QPushButton("Logout", objectName="logoutButton")
        self.logout_button.clicked.connect(self.logout)

        hl.addLayout(title_layout)
        hl.addStretch()
        hl.addLayout(status_layout)
        hl.addWidget(self.logout_button)
        parent_layout.addWidget(header)

    def create_stat_widget(self, layout, title, value, row, col):
        frame = QFrame(objectName="statFrame")
        fl = QVBoxLayout(frame)
        fl.setAlignment(Qt.AlignCenter)
        vlabel = QLabel(value, objectName="statValue")
        vlabel.setAlignment(Qt.AlignCenter)
        vlabel.setFont(QFont("Arial", 16, QFont.Bold))
        tlabel = QLabel(title, objectName="statTitle")
        tlabel.setAlignment(Qt.AlignCenter)
        tlabel.setFont(QFont("Arial", 10))
        fl.addWidget(vlabel)
        fl.addWidget(tlabel)
        layout.addWidget(frame, row, col)
        if not hasattr(self, 'stat_widgets'):
            self.stat_widgets = {}
        self.stat_widgets[title] = vlabel

    def create_overview_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(20)

        stats_frame = QGroupBox("System Statistics")
        stats_layout = QGridLayout(stats_frame)
        self.create_stat_widget(stats_layout, "Total Users", "0", 0, 0)
        self.create_stat_widget(stats_layout, "Active Elections", "0", 0, 1)
        self.create_stat_widget(stats_layout, "Total Votes Cast", "0", 0, 2)
        self.create_stat_widget(stats_layout, "Pending Candidates", "0", 1, 0)
        self.create_stat_widget(stats_layout, "System Uptime", "0h", 1, 1)
        self.create_stat_widget(stats_layout, "Last Activity", "N/A", 1, 2)
        layout.addWidget(stats_frame)

        activity_frame = QGroupBox("Recent Activity")
        activity_layout = QVBoxLayout(activity_frame)
        self.activity_table = QTableWidget()
        self.activity_table.setColumnCount(4)
        self.activity_table.setHorizontalHeaderLabels(["Time", "User", "Action", "Details"])
        self.activity_table.horizontalHeader().setStretchLastSection(True)
        self.activity_table.setAlternatingRowColors(True)
        activity_layout.addWidget(self.activity_table)
        layout.addWidget(activity_frame)

        actions_frame = QGroupBox("Quick Actions")
        actions_layout = QHBoxLayout(actions_frame)
        self.quick_create_election_btn = QPushButton("Create New Election")
        self.quick_create_election_btn.clicked.connect(self.create_new_election)
        self.quick_create_user_btn = QPushButton("Create User Account")
        self.quick_create_user_btn.clicked.connect(self.create_new_user)
        self.quick_backup_btn = QPushButton("Backup Database")
        self.quick_backup_btn.clicked.connect(self.backup_database)
        actions_layout.addWidget(self.quick_create_election_btn)
        actions_layout.addWidget(self.quick_create_user_btn)
        actions_layout.addWidget(self.quick_backup_btn)
        actions_layout.addStretch()
        layout.addWidget(actions_frame)

        self.tab_widget.addTab(widget, "Overview")

    def create_elections_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        controls = QFrame()
        cl = QHBoxLayout(controls)
        self.create_election_btn = QPushButton("Create Election")
        self.create_election_btn.clicked.connect(self.create_new_election)
        self.edit_election_btn = QPushButton("Edit Selected")
        self.edit_election_btn.clicked.connect(self.edit_selected_election)
        self.edit_election_btn.setEnabled(False)
        self.delete_election_btn = QPushButton("Delete Selected")
        self.delete_election_btn.clicked.connect(self.delete_selected_election)
        self.delete_election_btn.setEnabled(False)
        cl.addWidget(self.create_election_btn)
        cl.addWidget(self.edit_election_btn)
        cl.addWidget(self.delete_election_btn)
        cl.addStretch()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_elections)
        cl.addWidget(refresh_btn)
        layout.addWidget(controls)

        self.elections_table = QTableWidget()
        self.elections_table.setColumnCount(6)
        self.elections_table.setHorizontalHeaderLabels(
            ["ID", "Title", "Status", "Start Date", "End Date", "Candidates"]
        )
        self.elections_table.horizontalHeader().setStretchLastSection(True)
        self.elections_table.setAlternatingRowColors(True)
        self.elections_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.elections_table.itemSelectionChanged.connect(self.on_election_selection_changed)
        layout.addWidget(self.elections_table)

        self.tab_widget.addTab(widget, "Elections")

    def create_accounts_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        controls = QFrame()
        cl = QHBoxLayout(controls)
        self.create_account_btn = QPushButton("Create Account")
        self.create_account_btn.clicked.connect(self.create_new_user)
        self.edit_account_btn = QPushButton("Edit Selected")
        self.edit_account_btn.clicked.connect(self.edit_selected_account)
        self.edit_account_btn.setEnabled(False)
        self.toggle_account_btn = QPushButton("Toggle Status")
        self.toggle_account_btn.clicked.connect(self.toggle_account_status)
        self.toggle_account_btn.setEnabled(False)

        cl.addWidget(self.create_account_btn)
        cl.addWidget(self.edit_account_btn)
        cl.addWidget(self.toggle_account_btn)
        cl.addStretch()

        filter_label = QLabel("Filter by Role:")
        self.role_filter = QComboBox()
        self.role_filter.addItems(["All", "admin", "candidate", "voter"])
        self.role_filter.currentTextChanged.connect(self.filter_accounts)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_accounts)
        cl.addWidget(filter_label)
        cl.addWidget(self.role_filter)
        cl.addWidget(refresh_btn)
        layout.addWidget(controls)

        self.accounts_table = QTableWidget()
        self.accounts_table.setColumnCount(6)
        self.accounts_table.setHorizontalHeaderLabels(
            ["ID", "System ID", "Email", "Role", "Status", "Created"]
        )
        self.accounts_table.horizontalHeader().setStretchLastSection(True)
        self.accounts_table.setAlternatingRowColors(True)
        self.accounts_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.accounts_table.itemSelectionChanged.connect(self.on_account_selection_changed)
        layout.addWidget(self.accounts_table)

        self.tab_widget.addTab(widget, "Accounts")

    def create_candidates_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        controls = QFrame()
        cl = QHBoxLayout(controls)
        self.approve_candidate_btn = QPushButton("Approve Selected")
        self.approve_candidate_btn.clicked.connect(lambda: self.set_candidate_status(True))
        self.approve_candidate_btn.setEnabled(False)
        self.reject_candidate_btn = QPushButton("Reject Selected")
        self.reject_candidate_btn.clicked.connect(lambda: self.set_candidate_status(False))
        self.reject_candidate_btn.setEnabled(False)
        self.view_manifesto_btn = QPushButton("View Manifesto")
        self.view_manifesto_btn.clicked.connect(self.view_candidate_manifesto)
        self.view_manifesto_btn.setEnabled(False)

        cl.addWidget(self.approve_candidate_btn)
        cl.addWidget(self.reject_candidate_btn)
        cl.addWidget(self.view_manifesto_btn)
        cl.addStretch()

        filter_label = QLabel("Filter by Status:")
        self.candidate_filter = QComboBox()
        self.candidate_filter.addItems(["All", "pending", "approved", "rejected"])
        self.candidate_filter.currentTextChanged.connect(self.filter_candidates)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_candidates)
        cl.addWidget(filter_label)
        cl.addWidget(self.candidate_filter)
        cl.addWidget(refresh_btn)

        layout.addWidget(controls)

        self.candidates_table = QTableWidget()
        self.candidates_table.setColumnCount(8)
        self.candidates_table.setHorizontalHeaderLabels(
            ["ID", "User ID", "System ID", "Election", "Status", "Applied", "Approved By", "Photo"]
        )
        self.candidates_table.horizontalHeader().setStretchLastSection(True)
        self.candidates_table.setAlternatingRowColors(True)
        self.candidates_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.candidates_table.itemSelectionChanged.connect(self.on_candidate_selection_changed)
        layout.addWidget(self.candidates_table)

        self.tab_widget.addTab(widget, "Candidates")

    def create_results_tab(self):
        """Create a dedicated results and reports tab with comprehensive functionality."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)

        # Header section
        header_frame = QFrame()
        header_frame.setStyleSheet("""
            QFrame {
                background-color: #f8f9fa;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        header_layout = QVBoxLayout(header_frame)

        title_label = QLabel("📊 Election Results & Reports")
        title_label.setFont(QFont("Arial", 16, QFont.Bold))
        title_label.setStyleSheet("color: #2c3e50;")
        header_layout.addWidget(title_label)

        desc_label = QLabel("View comprehensive election results, analytics, and export reports")
        desc_label.setStyleSheet("color: #6c757d; font-size: 12px;")
        header_layout.addWidget(desc_label)

        layout.addWidget(header_frame)

        # Controls section
        controls_frame = QFrame()
        controls_frame.setStyleSheet("""
            QFrame {
                background-color: white;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        cl = QVBoxLayout(controls_frame)

        # First row - Election selection
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Select Election:"))

        self.results_election_combo = QComboBox()
        self.results_election_combo.setMinimumWidth(300)
        self.results_election_combo.currentIndexChanged.connect(self.on_results_election_selection_changed)
        row1.addWidget(self.results_election_combo)
        row1.addStretch()

        refresh_btn = QPushButton("🔄 Refresh Elections")
        refresh_btn.clicked.connect(self.load_results_elections)
        refresh_btn.setStyleSheet("""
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
        """)
        row1.addWidget(refresh_btn)
        cl.addLayout(row1)

        # Second row - Action buttons
        row2 = QHBoxLayout()

        self.view_details_btn = QPushButton("👁️ View Details")
        self.view_details_btn.clicked.connect(self.view_result_details)
        self.view_details_btn.setEnabled(True)
        self.view_details_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1e7e34;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)

        self.export_results_btn = QPushButton("📄 Export JSON/CSV")
        self.export_results_btn.clicked.connect(self.export_results)
        self.export_results_btn.setEnabled(True)
        self.export_results_btn.setStyleSheet("""
            QPushButton {
                background-color: #17a2b8;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #138496;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)

        self.export_pdf_btn = QPushButton("📋 Export PDF")
        self.export_pdf_btn.clicked.connect(self.export_results_pdf)
        self.export_pdf_btn.setEnabled(True)
        self.export_pdf_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)

        self.export_word_btn = QPushButton("📝 Export Word")
        self.export_word_btn.clicked.connect(self.export_results_word)
        self.export_word_btn.setEnabled(True)
        self.export_word_btn.setStyleSheet("""
            QPushButton {
                background-color: #6f42c1;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5a32a3;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)

        row2.addWidget(self.view_details_btn)
        row2.addWidget(self.export_results_btn)
        row2.addWidget(self.export_pdf_btn)
        row2.addWidget(self.export_word_btn)
        row2.addStretch()

        cl.addLayout(row2)
        layout.addWidget(controls_frame)

        # Results display area with better organization
        self.results_area = QScrollArea()
        self.results_area.setWidgetResizable(True)
        self.results_area.setStyleSheet("""
            QScrollArea {
                border: 1px solid #dee2e6;
                border-radius: 8px;
                background-color: white;
            }
        """)

        self.results_widget = QWidget()
        self.results_layout = QVBoxLayout(self.results_widget)
        self.results_layout.setSpacing(15)

        # Initialize with welcome message
        self.show_welcome_message()

        self.results_area.setWidget(self.results_widget)
        layout.addWidget(self.results_area)

        self.tab_widget.addTab(widget, "📊 Results & Reports")

        # Load elections on tab creation
        self.load_results_elections()

    def show_welcome_message(self):
        """Show welcome message when no election is selected."""
        self.clear_results_preview()

        welcome_widget = QWidget()
        welcome_layout = QVBoxLayout(welcome_widget)
        welcome_layout.setAlignment(Qt.AlignCenter)

        # Welcome icon and text
        welcome_label = QLabel("🎯 Welcome to Election Results & Reports")
        welcome_label.setFont(QFont("Arial", 18, QFont.Bold))
        welcome_label.setAlignment(Qt.AlignCenter)
        welcome_label.setStyleSheet("color: #2c3e50; margin: 20px;")
        welcome_layout.addWidget(welcome_label)

        desc_label = QLabel(
            "Select an election from the dropdown above to view comprehensive results, analytics, and export reports.")
        desc_label.setFont(QFont("Arial", 12))
        desc_label.setAlignment(Qt.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet("color: #6c757d; margin: 10px;")
        welcome_layout.addWidget(desc_label)

        # Features list
        features_label = QLabel("""
        <b>Available Features:</b><br>
        • 📊 Comprehensive election analytics<br>
        • 📈 Visual charts and graphs<br>
        • 📋 Professional PDF reports<br>
        • 📝 Editable Word documents<br>
        • 📄 JSON/CSV data export<br>
        • 🎯 Voter turnout analysis<br>
        • 🏆 Winner margin calculations
        """)
        features_label.setAlignment(Qt.AlignCenter)
        features_label.setStyleSheet("""
            QLabel {
                background-color: #f8f9fa;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                padding: 20px;
                margin: 20px;
            }
        """)
        welcome_layout.addWidget(features_label)

        self.results_layout.addWidget(welcome_widget)

    def on_results_election_selection_changed(self):
        """Handle election selection change with comprehensive error handling."""
        try:
            print("DEBUG: Election selection changed!")
            election_id = self.results_election_combo.currentData()
            print(f"DEBUG: Selected election ID: {election_id}")

            if election_id:
                print("DEBUG: Enabling all buttons...")
                self.view_details_btn.setEnabled(True)
                self.export_results_btn.setEnabled(True)
                self.export_pdf_btn.setEnabled(True)
                self.export_word_btn.setEnabled(True)
                print(f"DEBUG: Buttons enabled - View Details: {self.view_details_btn.isEnabled()}")
                print("DEBUG: Loading election results...")
                self.load_election_results()
                print("DEBUG: Election results loaded, charts should be visible")
            else:
                print("DEBUG: Disabling all buttons...")
                self.view_details_btn.setEnabled(False)
                self.export_results_btn.setEnabled(False)
                self.export_pdf_btn.setEnabled(False)
                self.export_word_btn.setEnabled(False)
                print("DEBUG: Showing welcome message...")
                self.show_welcome_message()

        except Exception as e:
            print(f"DEBUG: Exception in election selection: {e}")
            logger.error(f"Error in election selection: {e}")
            QMessageBox.warning(self, "Selection Error", f"Error selecting election: {str(e)}")
            self.show_welcome_message()

    def create_audit_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        controls = QFrame()
        cl = QHBoxLayout(controls)
        cl.addWidget(QLabel("Filter by Action:"))
        self.audit_filter = QComboBox()
        self.audit_filter.addItems([
            "All", "LOGIN_SUCCESS", "LOGIN_FAILED", "USER_CREATED",
            "ELECTION_CREATED", "ELECTION_STATUS_CHANGED", "VOTE_CAST",
            "CANDIDATE_APPROVED", "CANDIDATE_REJECTED", "RESULTS_EXPORTED"
        ])
        self.audit_filter.currentTextChanged.connect(self.filter_audit_logs)

        cl.addWidget(self.audit_filter)
        cl.addWidget(QLabel("Last:"))
        self.audit_days = QComboBox()
        self.audit_days.addItems(["7 days", "30 days", "90 days", "All time"])
        self.audit_days.currentTextChanged.connect(self.filter_audit_logs)
        cl.addWidget(self.audit_days)
        cl.addStretch()
        self.export_audit_btn = QPushButton("Export Logs")
        self.export_audit_btn.clicked.connect(self.export_audit_logs)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_audit_logs)
        cl.addWidget(self.export_audit_btn)
        cl.addWidget(refresh_btn)

        layout.addWidget(controls)

        self.audit_table = QTableWidget()
        self.audit_table.setColumnCount(6)
        self.audit_table.setHorizontalHeaderLabels(
            ["Timestamp", "User", "Action", "Resource", "Details", "IP Address"]
        )
        self.audit_table.horizontalHeader().setStretchLastSection(True)
        self.audit_table.setAlternatingRowColors(True)
        self.audit_table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.audit_table)

        self.tab_widget.addTab(widget, "Audit Logs")

    # ---------------- Styles ----------------

    def setup_styles(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #f8f9fa; }
            #headerFrame {
                background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
                    stop:0 #ffffff, stop:1 #f8f9fa);
                border-bottom: 2px solid #dee2e6;
            }
            #titleLabel { color: #2c3e50; }
            #welcomeLabel, #statusLabel, #updateLabel { color: #6c757d; }
            #logoutButton {
                background-color: #dc3545;
                color: white; border: none; border-radius:5px;
                padding: 8px 16px; font-weight:bold;
            }
            #logoutButton:hover { background-color: #c82333; }
            #mainTabs::pane { border:1px solid #dee2e6; background:white; }
            #mainTabs QTabBar::tab {
                background:#e9ecef; border:1px solid #dee2e6;
                border-bottom:none; padding:8px 20px; margin-right:2px;
            }
            #mainTabs QTabBar::tab:selected {
                background:white; border-bottom:1px solid white;
            }
            #mainTabs QTabBar::tab:hover { background:#f8f9fa; }
            #statFrame {
                background:white; border:1px solid #dee2e6;
                border-radius:8px; padding:15px; margin:5px;
            }
            #statTitle { color:#6c757d; }
            #statValue { color:#2c3e50; }
            QGroupBox {
                font-weight:bold; border:2px solid #dee2e6;
                border-radius:8px; margin-top:1ex; padding-top:15px;
            }
            QGroupBox::title { left:10px; padding:0 10px; }
            QPushButton {
                background-color:#007bff; color:white; border:none;
                border-radius:5px; padding:8px 16px; font-weight:bold;
            }
            QPushButton:hover { background-color:#0056b3; }
            QPushButton:disabled { background-color:#6c757d; }
            QTableWidget {
                gridline-color:#dee2e6; background:white;
                alternate-background-color:#f8f9fa;
            }
            QTableWidget::item:selected {
                background-color:#007bff; color:white;
            }
            QHeaderView::section {
                background:#e9ecef; border:1px solid #dee2e6;
                padding:8px; font-weight:bold;
            }
        """)

    # ---------------- Data Loading ----------------

    def load_initial_data(self):
        self.load_overview_data()
        self.load_elections()
        self.load_accounts()
        self.load_candidates()
        self.load_results_elections()
        self.load_audit_logs()

    def load_overview_data(self):
        try:
            total_users = len(select_records('users'))
            active_elections = len(select_records('elections', where_clause="status = 'active'"))
            total_votes = len(select_records('votes'))
            pending_candidates = len(select_records('candidates', where_clause="approval_status = 'pending'"))

            if hasattr(self, 'stat_widgets'):
                self.stat_widgets["Total Users"].setText(str(total_users))
                self.stat_widgets["Active Elections"].setText(str(active_elections))
                self.stat_widgets["Total Votes Cast"].setText(str(total_votes))
                self.stat_widgets["Pending Candidates"].setText(str(pending_candidates))
                self.stat_widgets["System Uptime"].setText("24h")
                self.stat_widgets["Last Activity"].setText(datetime.now().strftime('%H:%M'))

            self.load_recent_activity()
        except Exception as e:
            logger.error(f"Error loading overview data: {e}")

    def load_recent_activity(self):
        try:
            from audit import AuditLogger
            recent_logs = AuditLogger.get_audit_logs(limit=10)
            self.activity_table.setRowCount(len(recent_logs))
            for row, log in enumerate(recent_logs):
                t = log['timestamp'].strftime('%H:%M:%S') if log['timestamp'] else 'N/A'
                user = log['system_id'] if log['system_id'] else 'System'
                action = log['action'] or 'Unknown'
                details = (log['details'] or '') if isinstance(log['details'], str) else str(log['details'])
                self.activity_table.setItem(row, 0, QTableWidgetItem(t))
                self.activity_table.setItem(row, 1, QTableWidgetItem(user))
                self.activity_table.setItem(row, 2, QTableWidgetItem(action))
                self.activity_table.setItem(row, 3, QTableWidgetItem(details))
        except Exception as e:
            logger.error(f"Error loading recent activity: {e}")

    def load_elections(self):
        try:
            elections = select_records('elections', order_by='created_at DESC')
            self.elections_table.setRowCount(len(elections))
            for r, e in enumerate(elections):
                cand_count = len(select_records('candidates',
                                                where_clause='election_id = %s',
                                                where_params=[e['id']]))
                self.elections_table.setItem(r, 0, QTableWidgetItem(str(e['id'])))
                self.elections_table.setItem(r, 1, QTableWidgetItem(e['title']))
                self.elections_table.setItem(r, 2, QTableWidgetItem(e['status']))
                self.elections_table.setItem(
                    r, 3, QTableWidgetItem(
                        e['start_date'].strftime('%Y-%m-%d %H:%M') if e['start_date'] else 'N/A'
                    )
                )
                self.elections_table.setItem(
                    r, 4, QTableWidgetItem(
                        e['end_date'].strftime('%Y-%m-%d %H:%M') if e['end_date'] else 'N/A'
                    )
                )
                self.elections_table.setItem(r, 5, QTableWidgetItem(str(cand_count)))
        except Exception as e:
            logger.error(f"Error loading elections: {e}")

    def load_accounts(self):
        try:
            role_filter = self.role_filter.currentText()
            if role_filter == "All":
                accounts = select_records('users', order_by='created_at DESC')
            else:
                accounts = select_records('users',
                                          where_clause='role = %s',
                                          where_params=[role_filter],
                                          order_by='created_at DESC')
            self.accounts_table.setRowCount(len(accounts))
            for r, a in enumerate(accounts):
                status = "Active" if a['is_active'] else "Inactive"
                created = a['created_at'].strftime('%Y-%m-%d') if a['created_at'] else 'N/A'
                self.accounts_table.setItem(r, 0, QTableWidgetItem(str(a['id'])))
                self.accounts_table.setItem(r, 1, QTableWidgetItem(a['system_id']))
                self.accounts_table.setItem(r, 2, QTableWidgetItem(a.get('email') or 'N/A'))
                self.accounts_table.setItem(r, 3, QTableWidgetItem(a['role']))
                self.accounts_table.setItem(r, 4, QTableWidgetItem(status))
                self.accounts_table.setItem(r, 5, QTableWidgetItem(created))
        except Exception as e:
            logger.error(f"Error loading accounts: {e}")

    def load_candidates(self):
        try:
            status_filter = self.candidate_filter.currentText()
            query = """
            SELECT c.*, u.system_id, u.id as user_id_ref, e.title as election_title, a.system_id as approver_id
            FROM candidates c
            JOIN users u ON c.user_id = u.id
            JOIN elections e ON c.election_id = e.id
            LEFT JOIN users a ON c.approved_by = a.id
            """
            params = []
            if status_filter != "All":
                query += " WHERE c.approval_status = %s"
                params.append(status_filter)
            query += " ORDER BY c.created_at DESC"
            candidates = self.db.execute_query(query, params, fetch_all=True)
            self.candidates_table.setRowCount(len(candidates))
            for r, c in enumerate(candidates):
                applied = c['created_at'].strftime('%Y-%m-%d') if c['created_at'] else 'N/A'
                approver = c['approver_id'] or 'N/A'
                photo = "Yes" if c.get('photo_path') else "No"
                self.candidates_table.setItem(r, 0, QTableWidgetItem(str(c['id'])))
                self.candidates_table.setItem(r, 1, QTableWidgetItem(str(c['user_id'])))
                self.candidates_table.setItem(r, 2, QTableWidgetItem(c['system_id']))
                self.candidates_table.setItem(r, 3, QTableWidgetItem(c['election_title']))
                self.candidates_table.setItem(r, 4, QTableWidgetItem(c['approval_status']))
                self.candidates_table.setItem(r, 5, QTableWidgetItem(applied))
                self.candidates_table.setItem(r, 6, QTableWidgetItem(approver))
                self.candidates_table.setItem(r, 7, QTableWidgetItem(photo))
        except Exception as e:
            logger.error(f"Error loading candidates: {e}")

    def load_results_elections(self):
        try:
            elections = select_records('elections',
                                       where_clause="status IN ('completed','active')",
                                       order_by='created_at DESC')

            self.results_election_combo.clear()
            self.results_election_combo.addItem("Select an election...", None)
            for e in elections:
                self.results_election_combo.addItem(f"{e['title']} ({e['status']})", e['id'])
        except Exception as e:
            logger.error(f"Error loading results elections: {e}")



    def load_audit_logs(self):
        try:
            from audit import AuditLogger
            action_filter = self.audit_filter.currentText()
            days_filter = self.audit_days.currentText()
            if days_filter == "All time":
                start_date = None
            else:
                days = int(days_filter.split()[0])
                start_date = datetime.now() - timedelta(days=days)
            if action_filter == "All":
                logs = AuditLogger.get_audit_logs(start_date=start_date, limit=1000)
            else:
                logs = AuditLogger.get_audit_logs(action=action_filter, start_date=start_date, limit=1000)
            self.audit_table.setRowCount(len(logs))
            for r, log in enumerate(logs):
                ts = log['timestamp'].strftime('%Y-%m-%d %H:%M:%S') if log['timestamp'] else 'N/A'
                user = log['system_id'] if log['system_id'] else 'System'
                resource = f"{log['resource_type']}/{log['resource_id']}" if log['resource_type'] else 'N/A'
                details = (log['details'] or '') if isinstance(log['details'], str) else str(log['details'])
                ip = log['ip_address'] or 'N/A'
                self.audit_table.setItem(r, 0, QTableWidgetItem(ts))
                self.audit_table.setItem(r, 1, QTableWidgetItem(user))
                self.audit_table.setItem(r, 2, QTableWidgetItem(log['action'] or 'Unknown'))
                self.audit_table.setItem(r, 3, QTableWidgetItem(resource))
                self.audit_table.setItem(r, 4, QTableWidgetItem(details))
                self.audit_table.setItem(r, 5, QTableWidgetItem(ip))
        except Exception as e:
            logger.error(f"Error loading audit logs: {e}")

    # ---------------- Utility Selection Helpers ----------------

    def get_selected_row_data(self, table):
        if table.rowCount() == 0:
            return None
        selected = table.selectionModel().selectedRows()
        if not selected:
            return None
        row = selected[0].row()
        # Build a dict from visible columns (ID always first)
        return row

    def get_selected_id_from_table(self, table, id_column_index=0):
        selected = table.selectionModel().selectedRows()
        if not selected:
            return None
        row = selected[0].row()
        item = table.item(row, id_column_index)
        return int(item.text()) if item and item.text().isdigit() else None

    # ---------------- Event Handlers ----------------

    def on_election_selection_changed(self):
        has = bool(self.elections_table.selectionModel().selectedRows())
        self.edit_election_btn.setEnabled(has)
        self.delete_election_btn.setEnabled(has)

    def on_account_selection_changed(self):
        has = bool(self.accounts_table.selectionModel().selectedRows())
        self.edit_account_btn.setEnabled(has)
        self.toggle_account_btn.setEnabled(has)

    def on_candidate_selection_changed(self):
        has = bool(self.candidates_table.selectionModel().selectedRows())
        self.approve_candidate_btn.setEnabled(has)
        self.reject_candidate_btn.setEnabled(has)
        self.view_manifesto_btn.setEnabled(has)

    # ---------------- Filters ----------------

    def filter_accounts(self):
        self.load_accounts()

    def filter_candidates(self):
        self.load_candidates()

    def filter_audit_logs(self):
        self.load_audit_logs()

    # ---------------- Actions: Elections ----------------

    def create_new_election(self):
        dlg = ElectionDialog(self, mode="create")
        if dlg.exec_():
            data = dlg.result_data
            try:
                insert_record('elections', {
                    'title': data['title'],
                    'description': data['description'],
                    'start_date': data['start_date'],
                    'end_date': data['end_date'],
                    'status': data['status'],
                    'created_by': self.user_data['id']
                })
                # Re-fetch inserted id for logging
                new_row = select_records('elections',
                                         where_clause='title = %s AND start_date = %s',
                                         where_params=[data['title'], data['start_date']],
                                         order_by='id DESC', limit=1)
                if new_row:
                    eid = new_row[0]['id']
                    audit_logger.log_election_creation(
                        admin_user_id=self.user_data['id'],
                        election_id=eid,
                        title=data['title']
                    )
                self.load_elections()
                self.load_overview_data()
                QMessageBox.information(self, "Success", "Election created.")
            except Exception as e:
                logger.error(f"Create election error: {e}")
                QMessageBox.critical(self, "Error", f"Failed to create election:\n{e}")

    def edit_selected_election(self):
        eid = self.get_selected_id_from_table(self.elections_table)
        if not eid:
            return
        elections = select_records('elections', where_clause='id = %s', where_params=[eid])
        if not elections:
            QMessageBox.warning(self, "Not Found", "Election record not found.")
            return
        election = elections[0]
        dlg = ElectionDialog(self, mode="edit", election=election)
        if dlg.exec_():
            data = dlg.result_data
            try:
                old_status = election['status']
                update_record('elections', {
                    'title': data['title'],
                    'description': data['description'],
                    'start_date': data['start_date'],
                    'end_date': data['end_date'],
                    'status': data['status']
                }, 'id = %s', [eid])
                if old_status != data['status']:
                    audit_logger.log_election_status_change(
                        admin_user_id=self.user_data['id'],
                        election_id=eid,
                        old_status=old_status,
                        new_status=data['status']
                    )
                self.load_elections()
                self.load_overview_data()
                QMessageBox.information(self, "Success", "Election updated.")
            except Exception as e:
                logger.error(f"Edit election error: {e}")
                QMessageBox.critical(self, "Error", f"Failed to update election:\n{e}")

    def delete_selected_election(self):
        eid = self.get_selected_id_from_table(self.elections_table)
        if not eid:
            return
        reply = QMessageBox.question(self, "Confirm Delete",
                                     "Delete this election? This action cannot be undone.",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        try:
            # Attempt deletion (may fail due to FK constraints if votes/candidates exist)
            delete_record('elections', 'id = %s', [eid])
            audit_logger.log_action(
                user_id=self.user_data['id'],
                action="ELECTION_DELETED",
                resource_type='election',
                resource_id=eid,
                details={'deleted_by': self.user_data['system_id']}
            )
            self.load_elections()
            self.load_overview_data()
            QMessageBox.information(self, "Deleted", "Election deleted.")
        except Exception as e:
            logger.error(f"Delete election error: {e}")
            QMessageBox.critical(self, "Error",
                                 f"Failed to delete election (ensure no candidates/votes linked):\n{e}")

    # ---------------- Actions: Users ----------------

    def create_new_user(self):
        dlg = UserDialog(self, mode="create")
        if dlg.exec_():
            d = dlg.result_data
            try:
                system_id = AuthenticationManager.generate_system_id()
                pwd_hash = AuthenticationManager.hash_password(d['password'])
                sec_a_hash = None
                if d.get('security_answer'):
                    sec_a_hash = AuthenticationManager.hash_password(d['security_answer'].lower().strip())

                user_data = {
                    'system_id': system_id,
                    'email': d['email'],
                    'password_hash': pwd_hash,
                    'role': d['role'],
                    'security_question': d.get('security_question'),
                    'security_answer_hash': sec_a_hash,
                    'is_active': True
                }
                insert_record('users', user_data)

                # Retrieve new user id
                new_user = select_records('users',
                                          where_clause='system_id = %s',
                                          where_params=[system_id],
                                          limit=1)
                new_id = new_user[0]['id'] if new_user else None

                audit_logger.log_user_creation(
                    admin_user_id=self.user_data['id'],
                    new_user_id=new_id,
                    new_system_id=system_id,
                    role=d['role'],
                    ip_address="127.0.0.1"
                )

                self.load_accounts()
                self.load_overview_data()
                QMessageBox.information(self, "Success",
                                        f"User created.\nSystem ID: {system_id}")
            except Exception as e:
                logger.error(f"Create user error: {e}")
                QMessageBox.critical(self, "Error", f"Failed to create user:\n{e}")

    def edit_selected_account(self):
        uid = self.get_selected_id_from_table(self.accounts_table)
        if not uid:
            return
        users = select_records('users', where_clause='id = %s', where_params=[uid])
        if not users:
            QMessageBox.warning(self, "Not Found", "User record not found.")
            return
        user = users[0]
        dlg = UserDialog(self, mode="edit", user=user)
        if dlg.exec_():
            d = dlg.result_data
            try:
                update_fields = {
                    'email': d['email'],
                    'role': d['role']
                }
                if d.get('password'):
                    update_fields['password_hash'] = AuthenticationManager.hash_password(d['password'])
                update_record('users', update_fields, 'id = %s', [uid])
                audit_logger.log_action(
                    user_id=self.user_data['id'],
                    action="USER_UPDATED",
                    resource_type='user',
                    resource_id=uid,
                    details={'updated_fields': list(update_fields.keys())}
                )
                self.load_accounts()
                QMessageBox.information(self, "Success", "User updated.")
            except Exception as e:
                logger.error(f"Edit user error: {e}")
                QMessageBox.critical(self, "Error", f"Failed to update user:\n{e}")

    def toggle_account_status(self):
        uid = self.get_selected_id_from_table(self.accounts_table)
        if not uid:
            return
        users = select_records('users', where_clause='id = %s', where_params=[uid])
        if not users:
            return
        user = users[0]
        new_status = not user['is_active']
        try:
            update_record('users', {'is_active': new_status}, 'id = %s', [uid])
            action = "USER_ACTIVATED" if new_status else "USER_DEACTIVATED"
            audit_logger.log_user_status_change(
                admin_user_id=self.user_data['id'],
                target_user_id=uid,
                action=action
            )
            self.load_accounts()
            QMessageBox.information(self, "Success",
                                    f"User {'activated' if new_status else 'deactivated'}.")
        except Exception as e:
            logger.error(f"Toggle user status error: {e}")
            QMessageBox.critical(self, "Error", f"Failed to toggle status:\n{e}")

    # ---------------- Actions: Candidates ----------------

    def set_candidate_status(self, approve=True):
        cid = self.get_selected_id_from_table(self.candidates_table)
        if not cid:
            return
        candidates = select_records('candidates', where_clause='id = %s', where_params=[cid])
        if not candidates:
            return
        candidate = candidates[0]
        try:
            update_record('candidates', {
                'approval_status': 'approved' if approve else 'rejected',
                'approved_by': self.user_data['id'],
                'approved_at': datetime.now()
            }, 'id = %s', [cid])
            audit_logger.log_candidate_approval(
                admin_user_id=self.user_data['id'],
                candidate_id=cid,
                candidate_user_id=candidate['user_id'],
                approved=approve
            )
            self.load_candidates()
            self.load_overview_data()
            QMessageBox.information(self, "Success",
                                    f"Candidate {'approved' if approve else 'rejected'}.")
        except Exception as e:
            logger.error(f"Candidate approval error: {e}")
            QMessageBox.critical(self, "Error", f"Failed to update candidate:\n{e}")

    def view_candidate_manifesto(self):
        cid = self.get_selected_id_from_table(self.candidates_table)
        if not cid:
            return
        query = """
        SELECT c.*, u.system_id FROM candidates c
        JOIN users u ON c.user_id = u.id
        WHERE c.id = %s
        """
        rows = self.db.execute_query(query, [cid], fetch_all=True)
        if not rows:
            return
        dlg = ManifestoDialog(self, candidate=rows[0])
        dlg.exec_()

    # ---------------- Actions: Results ----------------

    def clear_results_preview(self):
        """Clear the results preview area completely."""
        if hasattr(self, 'results_layout') and self.results_layout:
            # Remove all widgets from the layout
            while self.results_layout.count():
                item = self.results_layout.takeAt(0)
                widget = item.widget()
                if widget:
                    widget.deleteLater()  # Properly delete the widget
                    widget.setParent(None)

            # Force layout update
            self.results_layout.update()
            self.results_widget.update()

    def show_loading_message(self):
        """Show loading message while fetching data."""
        # Clear everything first
        self.clear_results_preview()

        # Create a new loading widget
        self.loading_widget = QWidget()
        loading_layout = QVBoxLayout(self.loading_widget)
        loading_layout.setAlignment(Qt.AlignCenter)

        loading_label = QLabel("🔄 Loading election results...")
        loading_label.setFont(QFont("Arial", 14, QFont.Bold))
        loading_label.setAlignment(Qt.AlignCenter)
        loading_label.setStyleSheet("""
            QLabel {
                color: #007bff;
                background-color: #f8f9fa;
                border: 2px solid #007bff;
                border-radius: 8px;
                padding: 40px;
                margin: 20px;
            }
        """)
        loading_layout.addWidget(loading_label)

        # Add to layout
        self.results_layout.addWidget(self.loading_widget)

        # Force update
        self.results_widget.update()
        self.results_area.ensureVisible(0, 0)

    def show_error_message(self, message):
        """Show error message when something goes wrong."""
        # Clear everything first
        self.clear_results_preview()

        error_widget = QWidget()
        error_layout = QVBoxLayout(error_widget)
        error_layout.setAlignment(Qt.AlignCenter)

        error_label = QLabel("❌ Error")
        error_label.setFont(QFont("Arial", 16, QFont.Bold))
        error_label.setAlignment(Qt.AlignCenter)
        error_label.setStyleSheet("color: #dc3545; margin: 10px;")
        error_layout.addWidget(error_label)

        message_label = QLabel(message)
        message_label.setFont(QFont("Arial", 12))
        message_label.setAlignment(Qt.AlignCenter)
        message_label.setWordWrap(True)
        message_label.setStyleSheet("""
            QLabel {
                color: #6c757d;
                background-color: #f8f9fa;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                padding: 20px;
                margin: 10px;
            }
        """)
        error_layout.addWidget(message_label)

        self.results_layout.addWidget(error_widget)
        self.results_widget.update()

    def create_comprehensive_results_display(self, results, stats, ts):
        """Create a comprehensive results display with all components."""
        try:
            print("DEBUG: Creating comprehensive results display...")

            # Clear everything first
            self.clear_results_preview()

            # Force a process events to ensure clearing is complete
            QApplication.processEvents()

            # Create a main container widget
            main_container = QWidget()
            main_layout = QVBoxLayout(main_container)
            main_layout.setSpacing(20)
            main_layout.setContentsMargins(10, 10, 10, 10)

            # Election header
            header_widget = self.create_election_header(results, stats)
            main_layout.addWidget(header_widget)

            # Statistics cards
            stats_widget = self.create_statistics_cards(results, stats)
            main_layout.addWidget(stats_widget)

            # Results table
            table_widget = self.create_results_table(results)
            main_layout.addWidget(table_widget)

            # Analytics and insights
            analytics_widget = self.create_analytics_section(results, stats)
            main_layout.addWidget(analytics_widget)

            # Charts section
            charts_widget = self.create_charts_section(results, ts)
            main_layout.addWidget(charts_widget)

            # Add the main container to the results layout
            self.results_layout.addWidget(main_container)

            # Add stretch at the bottom
            self.results_layout.addStretch()

            # Force update and ensure visible
            self.results_widget.update()
            self.results_area.ensureVisible(0, 0)
            self.results_area.updateGeometry()

            # Process events to ensure display
            QApplication.processEvents()

            print("DEBUG: Comprehensive results display created successfully")

        except Exception as e:
            logger.error(f"Error creating results display: {e}")
            print(f"DEBUG: Error in create_comprehensive_results_display: {e}")
            self.show_error_message(f"Error creating results display: {str(e)}")

    def create_simple_results_display(self, results, stats):
        """Create a simple results display as fallback."""
        try:
            print("DEBUG: Creating simple results display...")

            # Clear everything first
            self.clear_results_preview()

            # Force a process events
            QApplication.processEvents()

            # Create a main container
            main_container = QWidget()
            main_layout = QVBoxLayout(main_container)
            main_layout.setSpacing(15)
            main_layout.setContentsMargins(10, 10, 10, 10)

            # Election header
            header_widget = QWidget()
            header_layout = QVBoxLayout(header_widget)

            title_label = QLabel(f"Election: {results.get('election_title', 'Unknown')}")
            title_label.setFont(QFont("Arial", 16, QFont.Bold))
            title_label.setAlignment(Qt.AlignCenter)
            title_label.setStyleSheet("""
                QLabel {
                    color: #2c3e50;
                    background-color: #f8f9fa;
                    border: 2px solid #007bff;
                    border-radius: 8px;
                    padding: 15px;
                    margin: 10px;
                }
            """)
            header_layout.addWidget(title_label)

            # Basic stats
            total_votes = results.get('total_votes', 0)
            eligible_voters = stats.get('eligible_voters', 0)
            turnout = stats.get('turnout_percentage', 0)

            stats_text = f"Total Votes: {total_votes} | Eligible Voters: {eligible_voters} | Turnout: {turnout:.1f}%"
            stats_label = QLabel(stats_text)
            stats_label.setFont(QFont("Arial", 12, QFont.Bold))
            stats_label.setAlignment(Qt.AlignCenter)
            stats_label.setStyleSheet("color: #6c757d; margin: 5px;")
            header_layout.addWidget(stats_label)

            main_layout.addWidget(header_widget)

            # Results table
            candidates = results.get('candidates', [])
            if candidates:
                table_widget = QWidget()
                table_layout = QVBoxLayout(table_widget)

                table_title = QLabel("Results:")
                table_title.setFont(QFont("Arial", 14, QFont.Bold))
                table_layout.addWidget(table_title)

                table = QTableWidget()
                table.setRowCount(len(candidates))
                table.setColumnCount(4)
                table.setHorizontalHeaderLabels(['Rank', 'Candidate', 'Votes', 'Percentage'])
                table.horizontalHeader().setStretchLastSection(True)
                table.setAlternatingRowColors(True)
                table.setStyleSheet("""
                    QTableWidget {
                        gridline-color: #dee2e6;
                        background-color: white;
                        alternate-background-color: #f8f9fa;
                        border: 1px solid #dee2e6;
                    }
                    QHeaderView::section {
                        background-color: #e9ecef;
                        border: 1px solid #dee2e6;
                        padding: 8px;
                        font-weight: bold;
                    }
                """)

                for i, candidate in enumerate(candidates):
                    table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
                    table.setItem(i, 1, QTableWidgetItem(candidate.get('candidate_name', 'Unknown')))
                    table.setItem(i, 2, QTableWidgetItem(str(candidate.get('votes', 0))))
                    table.setItem(i, 3, QTableWidgetItem(f"{candidate.get('percentage', 0):.1f}%"))

                table_layout.addWidget(table)
                main_layout.addWidget(table_widget)
            else:
                no_data_label = QLabel("No candidate results available")
                no_data_label.setAlignment(Qt.AlignCenter)
                no_data_label.setStyleSheet("""
                    QLabel {
                        color: #6c757d;
                        font-style: italic;
                        padding: 20px;
                        background-color: #f8f9fa;
                        border: 1px solid #dee2e6;
                        border-radius: 8px;
                        margin: 10px;
                    }
                """)
                main_layout.addWidget(no_data_label)

            # Add the main container to the results layout
            self.results_layout.addWidget(main_container)

            # Add stretch at the bottom
            self.results_layout.addStretch()

            # Force update
            self.results_widget.update()
            self.results_area.ensureVisible(0, 0)
            QApplication.processEvents()

            print("DEBUG: Simple results display created successfully")

        except Exception as e:
            error_label = QLabel(f"Error displaying results: {str(e)}")
            error_label.setAlignment(Qt.AlignCenter)
            error_label.setStyleSheet("""
                QLabel {
                    color: #dc3545;
                    background-color: #f8d7da;
                    border: 1px solid #f5c6cb;
                    border-radius: 8px;
                    padding: 20px;
                    margin: 10px;
                }
            """)
            self.results_layout.addWidget(error_label)
            self.results_widget.update()

    def load_election_results(self):
        """Load and display election results with comprehensive error handling."""
        try:
            election_id = self.results_election_combo.currentData()
            if not election_id:
                self.show_welcome_message()
                return

            print(f"DEBUG: Loading results for election_id: {election_id}")

            # Show loading message
            self.show_loading_message()

            # Force process events to show loading message
            QApplication.processEvents()

            # Get election data with error handling
            try:
                print("DEBUG: Calling voting_manager.get_election_results...")
                results = voting_manager.get_election_results(election_id)
                print(f"DEBUG: Got results: {results}")

                print("DEBUG: Calling voting_manager.get_vote_statistics...")
                stats = voting_manager.get_vote_statistics(election_id)
                print(f"DEBUG: Got stats: {stats}")

                print("DEBUG: Calling voting_manager.get_election_time_series...")
                ts = voting_manager.get_election_time_series(election_id, 'hour')
                print(f"DEBUG: Got time series: {ts}")

            except Exception as e:
                logger.error(f"Error getting election data: {e}")
                print(f"DEBUG: Exception getting data: {e}")
                self.show_error_message(f"Failed to load election data: {str(e)}")
                return

            if not results:
                print("DEBUG: No results returned")
                self.show_error_message(
                    "No results available for this election. The election may not have any votes yet.")
                return

            print("DEBUG: Creating comprehensive results display...")

            # Clear previous content with a small delay
            QTimer.singleShot(100, lambda: self._create_results_with_delay(results, stats, ts))

        except Exception as e:
            logger.error(f"Error loading election results: {e}")
            print(f"DEBUG: Top-level exception: {e}")
            self.show_error_message(f"Error loading results: {str(e)}")

    def _create_results_with_delay(self, results, stats, ts):
        """Helper method to create results with a small delay"""
        try:
            # Create comprehensive results display
            self.create_comprehensive_results_display(results, stats, ts)
            print("DEBUG: Results display created successfully")
        except Exception as e:
            print(f"DEBUG: Error creating display: {e}")
            logger.error(f"Error creating results display: {e}")
            # Fallback to simple display
            self.create_simple_results_display(results, stats)

    def create_election_header(self, results, stats):
        """Create election header with title and basic info."""
        header_widget = QWidget()
        header_layout = QVBoxLayout(header_widget)

        # Election title
        title_label = QLabel(f"🏆 {results.get('election_title', 'Election Results')}")
        title_label.setFont(QFont("Arial", 18, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("""
            QLabel {
                color: #2c3e50;
                background-color: #f8f9fa;
                border: 2px solid #007bff;
                border-radius: 8px;
                padding: 15px;
                margin: 5px;
            }
        """)
        header_layout.addWidget(title_label)

        # Basic info
        info_layout = QHBoxLayout()

        total_votes = results.get('total_votes', 0)
        eligible_voters = stats.get('eligible_voters', 0)
        turnout = stats.get('turnout_percentage', 0)

        info_text = f"📊 Total Votes: {total_votes} | 👥 Eligible Voters: {eligible_voters} | 📈 Turnout: {turnout:.1f}%"
        info_label = QLabel(info_text)
        info_label.setFont(QFont("Arial", 12, QFont.Bold))
        info_label.setAlignment(Qt.AlignCenter)
        info_label.setStyleSheet("color: #6c757d; margin: 5px;")
        info_layout.addWidget(info_label)

        header_layout.addLayout(info_layout)
        return header_widget

    def create_statistics_cards(self, results, stats):
        """Create statistics cards widget."""
        cards_widget = QWidget()
        cards_layout = QHBoxLayout(cards_widget)

        # Define stat cards
        stat_cards = [
            ("Total Votes", str(results.get('total_votes', 0)), "#007bff"),
            ("Eligible Voters", str(stats.get('eligible_voters', 0)), "#28a745"),
            ("Turnout", f"{stats.get('turnout_percentage', 0):.1f}%", "#ffc107"),
            ("Candidates", str(len(results.get('candidates', []))), "#6f42c1")
        ]

        for title, value, color in stat_cards:
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {color};
                    border-radius: 10px;
                    padding: 15px;
                    margin: 5px;
                }}
                QLabel {{
                    color: white;
                    font-weight: bold;
                }}
            """)
            card_layout = QVBoxLayout(card)

            value_label = QLabel(value)
            value_label.setFont(QFont("Arial", 20, QFont.Bold))
            value_label.setAlignment(Qt.AlignCenter)

            title_label = QLabel(title)
            title_label.setFont(QFont("Arial", 10))
            title_label.setAlignment(Qt.AlignCenter)

            card_layout.addWidget(value_label)
            card_layout.addWidget(title_label)
            cards_layout.addWidget(card)

        return cards_widget

    def create_results_table(self, results):
        """Create results table widget."""
        table_widget = QWidget()
        table_layout = QVBoxLayout(table_widget)

        # Table title
        title_label = QLabel("📊 Detailed Results")
        title_label.setFont(QFont("Arial", 14, QFont.Bold))
        title_label.setStyleSheet("color: #2c3e50; margin: 10px 0;")
        table_layout.addWidget(title_label)

        # Create table
        table = QTableWidget()
        candidates = results.get('candidates', [])

        if candidates:
            table.setRowCount(len(candidates))
            table.setColumnCount(4)
            table.setHorizontalHeaderLabels(['Rank', 'Candidate', 'Votes', 'Percentage'])
            table.horizontalHeader().setStretchLastSection(True)
            table.setAlternatingRowColors(True)
            table.setStyleSheet("""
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

            # Populate table
            for i, candidate in enumerate(candidates):
                rank_item = QTableWidgetItem(str(i + 1))
                name_item = QTableWidgetItem(candidate.get('candidate_name', 'Unknown'))
                votes_item = QTableWidgetItem(str(candidate.get('votes', 0)))
                percentage_item = QTableWidgetItem(f"{candidate.get('percentage', 0):.1f}%")

                table.setItem(i, 0, rank_item)
                table.setItem(i, 1, name_item)
                table.setItem(i, 2, votes_item)
                table.setItem(i, 3, percentage_item)

                # Highlight winner
                if i == 0:
                    for j in range(4):
                        table.item(i, j).setBackground(QColor('#d4edda'))
                        table.item(i, j).setFont(QFont("Arial", 10, QFont.Bold))

            table_layout.addWidget(table)
        else:
            no_data_label = QLabel("No candidate results available")
            no_data_label.setAlignment(Qt.AlignCenter)
            no_data_label.setStyleSheet("color: #6c757d; font-style: italic; padding: 20px;")
            table_layout.addWidget(no_data_label)

        return table_widget

    def create_analytics_section(self, results, stats):
        """Create analytics and insights section."""
        analytics_widget = QWidget()
        analytics_layout = QVBoxLayout(analytics_widget)

        # Analytics title
        title_label = QLabel("📈 Analytics & Insights")
        title_label.setFont(QFont("Arial", 14, QFont.Bold))
        title_label.setStyleSheet("color: #2c3e50; margin: 10px 0;")
        analytics_layout.addWidget(title_label)

        # Generate insights
        insights = self.generate_election_insights(results, stats)

        for insight in insights:
            insight_label = QLabel(insight)
            insight_label.setWordWrap(True)
            insight_label.setStyleSheet("""
                QLabel {
                    background-color: #f8f9fa;
                    border-left: 4px solid #007bff;
                    padding: 10px;
                    margin: 5px;
                    border-radius: 4px;
                }
            """)
            analytics_layout.addWidget(insight_label)

        return analytics_widget

    def generate_election_insights(self, results, stats):
        """Generate analytical insights for the election."""
        insights = []
        candidates = results.get('candidates', [])
        total_votes = results.get('total_votes', 0)
        turnout = stats.get('turnout_percentage', 0)

        if candidates:
            winner = candidates[0]
            winner_name = winner.get('candidate_name', 'Unknown')
            winner_percentage = winner.get('percentage', 0)

            # Winner analysis
            if len(candidates) > 1:
                second_place = candidates[1]
                margin = winner.get('votes', 0) - second_place.get('votes', 0)
                margin_percentage = (margin / total_votes * 100) if total_votes > 0 else 0

                if margin_percentage > 20:
                    insights.append(
                        f"🏆 <b>Landslide Victory:</b> {winner_name} won by a significant margin of {margin_percentage:.1f}%")
                elif margin_percentage > 5:
                    insights.append(
                        f"🥇 <b>Clear Winner:</b> {winner_name} secured victory with a {margin_percentage:.1f}% lead")
                else:
                    insights.append(
                        f"⚡ <b>Close Race:</b> {winner_name} won by a narrow margin of {margin_percentage:.1f}%")
            else:
                insights.append(f"👑 <b>Sole Candidate:</b> {winner_name} ran unopposed")

            # Turnout analysis
            if turnout >= 80:
                insights.append(
                    f"🎯 <b>Exceptional Turnout:</b> {turnout:.1f}% participation indicates high voter engagement")
            elif turnout >= 60:
                insights.append(
                    f"✅ <b>Good Turnout:</b> {turnout:.1f}% participation shows healthy democratic participation")
            elif turnout >= 40:
                insights.append(
                    f"⚠️ <b>Moderate Turnout:</b> {turnout:.1f}% participation suggests room for improvement in voter engagement")
            else:
                insights.append(
                    f"📉 <b>Low Turnout:</b> {turnout:.1f}% participation indicates need for voter mobilization")

            # Competition analysis
            if len(candidates) >= 3:
                insights.append(
                    f"🏁 <b>Multi-Candidate Race:</b> {len(candidates)} candidates created a competitive environment")
            elif len(candidates) == 2:
                insights.append(
                    f"⚔️ <b>Two-Candidate Race:</b> Direct competition between {len(candidates)} candidates")

        return insights

    def create_charts_section(self, results, ts):
        """Create charts section with visualizations."""
        charts_widget = QWidget()
        charts_layout = QVBoxLayout(charts_widget)
        charts_layout.setSpacing(10)

        # Charts title
        title_label = QLabel("📊 Visual Analytics & Reports")
        title_label.setFont(QFont("Arial", 14, QFont.Bold))
        title_label.setStyleSheet("color: #2c3e50; margin: 10px 0;")
        charts_layout.addWidget(title_label)

        try:
            print("DEBUG: Creating charts section...")
            election_id = self.results_election_combo.currentData()
            print(f"DEBUG: Election ID for charts: {election_id}")

            # Import chart builders
            build_line_percentage_figure, build_bar_results_figure, build_pie_results_figure = _import_chart_builders()

            # Create a scrollable container for charts
            scroll_area = QScrollArea()
            scroll_area.setWidgetResizable(True)
            scroll_area.setMinimumHeight(400)
            scroll_content = QWidget()
            scroll_layout = QVBoxLayout(scroll_content)
            scroll_layout.setSpacing(15)

            # Track if any charts were created
            charts_created = False

            # Bar chart
            if results and results.get('candidates'):
                print("DEBUG: Creating bar chart...")
                try:
                    bar_group = QGroupBox("📊 Results Bar Chart")
                    bar_group.setStyleSheet("""
                        QGroupBox {
                            font-weight: bold;
                            border: 2px solid #dee2e6;
                            border-radius: 8px;
                            margin-top: 1ex;
                            padding-top: 10px;
                            background-color: white;
                        }
                        QGroupBox::title {
                            subcontrol-origin: margin;
                            left: 10px;
                            padding: 0 5px 0 5px;
                        }
                    """)
                    bar_layout = QVBoxLayout(bar_group)
                    bar_fig = build_bar_results_figure(results)
                    bar_canvas = self._make_canvas(bar_fig)
                    bar_canvas.setMinimumHeight(300)
                    bar_layout.addWidget(bar_canvas)
                    scroll_layout.addWidget(bar_group)
                    charts_created = True
                    print("DEBUG: Bar chart created successfully")
                except Exception as e:
                    print(f"DEBUG: Error creating bar chart: {e}")
                    logger.error(f"Error creating bar chart: {e}")

            # Pie chart
            if results and results.get('candidates'):
                print("DEBUG: Creating pie chart...")
                try:
                    pie_group = QGroupBox("🥧 Results Pie Chart")
                    pie_group.setStyleSheet("""
                        QGroupBox {
                            font-weight: bold;
                            border: 2px solid #dee2e6;
                            border-radius: 8px;
                            margin-top: 1ex;
                            padding-top: 10px;
                            background-color: white;
                        }
                        QGroupBox::title {
                            subcontrol-origin: margin;
                            left: 10px;
                            padding: 0 5px 0 5px;
                        }
                    """)
                    pie_layout = QVBoxLayout(pie_group)
                    pie_fig = build_pie_results_figure(results)
                    pie_canvas = self._make_canvas(pie_fig)
                    pie_canvas.setMinimumHeight(300)
                    pie_layout.addWidget(pie_canvas)
                    scroll_layout.addWidget(pie_group)
                    charts_created = True
                    print("DEBUG: Pie chart created successfully")
                except Exception as e:
                    print(f"DEBUG: Error creating pie chart: {e}")
                    logger.error(f"Error creating pie chart: {e}")

            # Line chart
            if ts and ts.get('labels') and ts.get('series'):
                print("DEBUG: Creating line chart...")
                try:
                    line_group = QGroupBox("📈 Voting Trends Over Time")
                    line_group.setStyleSheet("""
                        QGroupBox {
                            font-weight: bold;
                            border: 2px solid #dee2e6;
                            border-radius: 8px;
                            margin-top: 1ex;
                            padding-top: 10px;
                            background-color: white;
                        }
                        QGroupBox::title {
                            subcontrol-origin: margin;
                            left: 10px;
                            padding: 0 5px 0 5px;
                        }
                    """)
                    line_layout = QVBoxLayout(line_group)
                    line_fig = build_line_percentage_figure(ts)
                    line_canvas = self._make_canvas(line_fig)
                    line_canvas.setMinimumHeight(300)
                    line_layout.addWidget(line_canvas)
                    scroll_layout.addWidget(line_group)
                    charts_created = True
                    print("DEBUG: Line chart created successfully")
                except Exception as e:
                    print(f"DEBUG: Error creating line chart: {e}")
                    logger.error(f"Error creating line chart: {e}")

            # If no charts available, show message
            if not charts_created:
                no_charts_label = QLabel("No chart data available for this election")
                no_charts_label.setAlignment(Qt.AlignCenter)
                no_charts_label.setStyleSheet("""
                    QLabel {
                        color: #6c757d;
                        font-style: italic;
                        padding: 40px;
                        background-color: #f8f9fa;
                        border: 2px dashed #dee2e6;
                        border-radius: 8px;
                        margin: 10px;
                    }
                """)
                scroll_layout.addWidget(no_charts_label)

            # Set up scroll area
            scroll_area.setWidget(scroll_content)
            scroll_area.setStyleSheet("""
                QScrollArea {
                    border: 1px solid #dee2e6;
                    border-radius: 8px;
                    background-color: #f8f9fa;
                }
            """)
            charts_layout.addWidget(scroll_area)

            # Force update
            charts_widget.update()
            QApplication.processEvents()

            print("DEBUG: Charts section created successfully")

        except ImportError as e:
            print(f"DEBUG: Charts module not available: {e}")
            logger.warning(f"Charts module not available: {e}")
            error_label = QLabel("Charts not available: matplotlib or charts module not installed")
            error_label.setAlignment(Qt.AlignCenter)
            error_label.setStyleSheet("""
                QLabel {
                    color: #6c757d;
                    font-style: italic;
                    padding: 20px;
                    background-color: #f8f9fa;
                    border: 1px solid #dee2e6;
                    border-radius: 8px;
                }
            """)
            charts_layout.addWidget(error_label)
        except Exception as e:
            print(f"DEBUG: Error creating charts: {e}")
            logger.error(f"Error creating charts: {e}")
            error_label = QLabel(f"Charts not available: {str(e)}")
            error_label.setAlignment(Qt.AlignCenter)
            error_label.setStyleSheet("""
                QLabel {
                    color: #dc3545;
                    padding: 20px;
                    background-color: #f8d7da;
                    border: 1px solid #f5c6cb;
                    border-radius: 8px;
                }
            """)
            charts_layout.addWidget(error_label)

        return charts_widget

    def export_results_pdf(self):
        """Export PDF button handler with comprehensive error handling."""
        try:
            print("DEBUG: Export PDF button clicked!")
            election_id = self.results_election_combo.currentData()
            print(f"DEBUG: Election ID from combo: {election_id}")

            if not election_id:
                print("DEBUG: No election selected")
                QMessageBox.warning(self, "No Election Selected", "Please select an election to export.")
                return

            print("DEBUG: Trying to import ReportLab...")
            # Try to import ReportLab
            from reportlab.lib.pagesizes import letter, A4
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            from reportlab.lib import colors
            from reportlab.lib.enums import TA_CENTER, TA_LEFT
        except ImportError:
            QMessageBox.warning(self, "Missing Dependency",
                                "ReportLab library is required for PDF export.\n"
                                "Please install it using: pip install reportlab")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Results as PDF",
            f"election_{election_id}_results.pdf",
            "PDF Files (*.pdf)"
        )

        if not file_path:
            return

        try:
            # Use same logic as web app - no admin_user_id parameter
            results = voting_manager.get_election_results(election_id)
            stats = voting_manager.get_vote_statistics(election_id)

            if not results:
                # Create default results structure like the web app does
                from db import select_records
                elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
                if elections:
                    election = elections[0]
                    results = {
                        'election_id': election_id,
                        'election_title': election.get('title', 'Unknown Election'),
                        'total_votes': 0,
                        'candidates': []
                    }
                    stats = {
                        'election_id': election_id,
                        'total_votes': 0,
                        'eligible_voters': 0,
                        'turnout_percentage': 0
                    }
                else:
                    QMessageBox.information(self, "No Data", "No results available for this election yet.")
                    return

            # Create PDF document
            doc = SimpleDocTemplate(file_path, pagesize=A4,
                                    rightMargin=72, leftMargin=72,
                                    topMargin=72, bottomMargin=18)

            # Define styles
            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=18,
                spaceAfter=30,
                alignment=TA_CENTER,
                textColor=colors.darkblue
            )

            heading_style = ParagraphStyle(
                'CustomHeading',
                parent=styles['Heading2'],
                fontSize=14,
                spaceAfter=12,
                textColor=colors.darkblue
            )

            # Build content
            story = []

            # Title
            story.append(Paragraph("MSU Voting System", title_style))
            story.append(Paragraph("Election Results Report", title_style))
            story.append(Spacer(1, 20))

            # Election info
            story.append(Paragraph(f"<b>Election:</b> {results.get('election_title', 'Unknown')}", styles['Normal']))
            story.append(
                Paragraph(f"<b>Report Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
            story.append(
                Paragraph(f"<b>Generated By:</b> {self.user_data.get('system_id', 'Admin')}", styles['Normal']))
            story.append(Spacer(1, 20))

            # Summary statistics
            story.append(Paragraph("Executive Summary", heading_style))
            total_votes = results.get('total_votes', 0)
            eligible_voters = stats.get('eligible_voters', 0)
            turnout = stats.get('turnout_percentage', 0)

            summary_data = [
                ['Metric', 'Value'],
                ['Total Votes Cast', str(total_votes)],
                ['Eligible Voters', str(eligible_voters)],
                ['Turnout Percentage', f"{turnout:.1f}%"],
                ['Number of Candidates', str(len(results.get('candidates', [])))]
            ]

            summary_table = Table(summary_data)
            summary_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))

            story.append(summary_table)
            story.append(Spacer(1, 20))

            # Detailed results
            story.append(Paragraph("Detailed Results", heading_style))
            candidates = results.get('candidates', [])

            if candidates:
                results_data = [['Rank', 'Candidate', 'Votes', 'Percentage']]
                for i, candidate in enumerate(candidates):
                    results_data.append([
                        str(i + 1),
                        candidate.get('candidate_name', 'Unknown'),
                        str(candidate.get('votes', 0)),
                        f"{candidate.get('percentage', 0):.1f}%"
                    ])

                results_table = Table(results_data)
                results_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.darkblue),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 12),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.lightgrey),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey])
                ]))

                story.append(results_table)
                story.append(Spacer(1, 20))

            # Analytics and insights
            story.append(Paragraph("Analytics & Insights", heading_style))

            insights = []
            if candidates:
                winner = candidates[0]
                winner_name = winner.get('candidate_name', 'Unknown')
                winner_percentage = winner.get('percentage', 0)

                if len(candidates) > 1:
                    second_place = candidates[1]
                    margin = winner.get('votes', 0) - second_place.get('votes', 0)
                    margin_percentage = (margin / total_votes * 100) if total_votes > 0 else 0

                    if margin_percentage > 20:
                        insights.append(
                            f"• Landslide Victory: {winner_name} won by a significant margin of {margin_percentage:.1f}%")
                    elif margin_percentage > 5:
                        insights.append(
                            f"• Clear Winner: {winner_name} secured victory with a {margin_percentage:.1f}% lead")
                    else:
                        insights.append(
                            f"• Close Race: {winner_name} won by a narrow margin of {margin_percentage:.1f}%")

                if turnout >= 80:
                    insights.append(
                        f"• Exceptional Turnout: {turnout:.1f}% participation indicates high voter engagement")
                elif turnout >= 60:
                    insights.append(
                        f"• Good Turnout: {turnout:.1f}% participation shows healthy democratic participation")
                elif turnout >= 40:
                    insights.append(f"• Moderate Turnout: {turnout:.1f}% participation suggests room for improvement")
                else:
                    insights.append(
                        f"• Low Turnout: {turnout:.1f}% participation indicates need for voter mobilization")

            for insight in insights:
                story.append(Paragraph(insight, styles['Normal']))
                story.append(Spacer(1, 6))

            # Footer
            story.append(Spacer(1, 30))
            story.append(
                Paragraph(f"Report generated by MSU Voting System on {datetime.now().strftime('%Y-%m-%d at %H:%M:%S')}",
                          styles['Normal']))

            # Build PDF
            doc.build(story)

            QMessageBox.information(self, "Export Successful",
                                    f"PDF report exported successfully to:\n{file_path}")

        except Exception as e:
            logger.error(f"PDF export error: {e}")
            QMessageBox.critical(self, "Export Error", f"Failed to export PDF:\n{str(e)}")

    def export_results_word(self):
        """Export Word button handler with comprehensive error handling."""
        try:
            print("DEBUG: Export Word button clicked!")
            election_id = self.results_election_combo.currentData()
            print(f"DEBUG: Election ID from combo: {election_id}")

            if not election_id:
                print("DEBUG: No election selected")
                QMessageBox.warning(self, "No Election Selected", "Please select an election to export.")
                return

            print("DEBUG: Trying to import python-docx...")
            from docx import Document
            from docx.shared import Inches, Pt
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.enum.table import WD_TABLE_ALIGNMENT
            from docx.oxml.shared import OxmlElement, qn
        except ImportError:
            QMessageBox.warning(self, "Missing Dependency",
                                "python-docx library is required for Word export.\n"
                                "Please install it using: pip install python-docx")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "Export Results as Word Document",
            f"election_{election_id}_results.docx",
            "Word Documents (*.docx)"
        )

        if not file_path:
            return

        try:
            # Use same logic as web app - no admin_user_id parameter
            results = voting_manager.get_election_results(election_id)
            stats = voting_manager.get_vote_statistics(election_id)

            if not results:
                # Create default results structure like the web app does
                from db import select_records
                elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
                if elections:
                    election = elections[0]
                    results = {
                        'election_id': election_id,
                        'election_title': election.get('title', 'Unknown Election'),
                        'total_votes': 0,
                        'candidates': []
                    }
                    stats = {
                        'election_id': election_id,
                        'total_votes': 0,
                        'eligible_voters': 0,
                        'turnout_percentage': 0
                    }
                else:
                    QMessageBox.information(self, "No Data", "No results available for this election yet.")
                    return

            # Create Word document
            doc = Document()

            # Title
            title = doc.add_heading('MSU Voting System - Election Results Report', 0)
            title.alignment = WD_ALIGN_PARAGRAPH.CENTER

            # Election info
            doc.add_heading('Election Information', level=1)
            election_info = doc.add_paragraph()
            election_info.add_run('Election: ').bold = True
            election_info.add_run(results.get('election_title', 'Unknown'))
            election_info.add_run('\nReport Generated: ').bold = True
            election_info.add_run(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            election_info.add_run('\nGenerated By: ').bold = True
            election_info.add_run(self.user_data.get('system_id', 'Admin'))

            # Executive Summary
            doc.add_heading('Executive Summary', level=1)
            total_votes = results.get('total_votes', 0)
            eligible_voters = stats.get('eligible_voters', 0)
            turnout = stats.get('turnout_percentage', 0)

            summary_para = doc.add_paragraph()
            summary_para.add_run(f'Total Votes Cast: {total_votes}\n').bold = True
            summary_para.add_run(f'Eligible Voters: {eligible_voters}\n').bold = True
            summary_para.add_run(f'Turnout Percentage: {turnout:.1f}%\n').bold = True
            summary_para.add_run(f'Number of Candidates: {len(results.get("candidates", []))}').bold = True

            # Detailed Results
            doc.add_heading('Detailed Results', level=1)
            candidates = results.get('candidates', [])

            if candidates:
                # Create results table
                table = doc.add_table(rows=1, cols=4)
                table.style = 'Table Grid'
                table.alignment = WD_TABLE_ALIGNMENT.CENTER

                # Header row
                hdr_cells = table.rows[0].cells
                hdr_cells[0].text = 'Rank'
                hdr_cells[1].text = 'Candidate'
                hdr_cells[2].text = 'Votes'
                hdr_cells[3].text = 'Percentage'

                # Make header bold
                for cell in hdr_cells:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.bold = True

                # Add data rows
                for i, candidate in enumerate(candidates):
                    row_cells = table.add_row().cells
                    row_cells[0].text = str(i + 1)
                    row_cells[1].text = candidate.get('candidate_name', 'Unknown')
                    row_cells[2].text = str(candidate.get('votes', 0))
                    row_cells[3].text = f"{candidate.get('percentage', 0):.1f}%"

            # Analytics and insights
            doc.add_heading('Analytics & Insights', level=1)

            if candidates:
                winner = candidates[0]
                winner_name = winner.get('candidate_name', 'Unknown')
                winner_percentage = winner.get('percentage', 0)

                insights_para = doc.add_paragraph()

                if len(candidates) > 1:
                    second_place = candidates[1]
                    margin = winner.get('votes', 0) - second_place.get('votes', 0)
                    margin_percentage = (margin / total_votes * 100) if total_votes > 0 else 0

                    if margin_percentage > 20:
                        insights_para.add_run(
                            f'• Landslide Victory: {winner_name} won by a significant margin of {margin_percentage:.1f}%\n').bold = True
                    elif margin_percentage > 5:
                        insights_para.add_run(
                            f'• Clear Winner: {winner_name} secured victory with a {margin_percentage:.1f}% lead\n').bold = True
                    else:
                        insights_para.add_run(
                            f'• Close Race: {winner_name} won by a narrow margin of {margin_percentage:.1f}%\n').bold = True

                if turnout >= 80:
                    insights_para.add_run(
                        f'• Exceptional Turnout: {turnout:.1f}% participation indicates high voter engagement\n').bold = True
                elif turnout >= 60:
                    insights_para.add_run(
                        f'• Good Turnout: {turnout:.1f}% participation shows healthy democratic participation\n').bold = True
                elif turnout >= 40:
                    insights_para.add_run(
                        f'• Moderate Turnout: {turnout:.1f}% participation suggests room for improvement\n').bold = True
                else:
                    insights_para.add_run(
                        f'• Low Turnout: {turnout:.1f}% participation indicates need for voter mobilization\n').bold = True

            # Footer
            doc.add_paragraph()
            footer_para = doc.add_paragraph(
                f'Report generated by MSU Voting System on {datetime.now().strftime("%Y-%m-%d at %H:%M:%S")}')
            footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

            # Save document
            doc.save(file_path)

            QMessageBox.information(self, "Export Successful",
                                    f"Word document exported successfully to:\n{file_path}")

        except Exception as e:
            logger.error(f"Word export error: {e}")
            QMessageBox.critical(self, "Export Error", f"Failed to export Word document:\n{str(e)}")

    def view_result_details(self):
        """View Details button handler with comprehensive error handling."""
        try:
            print("DEBUG: View Details button clicked!")
            election_id = self.results_election_combo.currentData()
            print(f"DEBUG: Election ID from combo: {election_id}")

            if not election_id:
                print("DEBUG: No election selected")
                QMessageBox.warning(self, "No Election Selected", "Please select an election to view details.")
                return

            print("DEBUG: Getting election results from voting_manager...")
            # Use same logic as web app - no admin_user_id parameter
            results = voting_manager.get_election_results(election_id)
            print(f"DEBUG: Voting manager returned: {results}")

            if not results:
                print("DEBUG: No results from voting_manager, creating default structure...")
                # Create a default results structure like the web app does
                from db import select_records
                elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
                print(f"DEBUG: Found elections from DB: {elections}")

                if elections:
                    election = elections[0]
                    results = {
                        'election_id': election_id,
                        'election_title': election.get('title', 'Unknown Election'),
                        'total_votes': 0,
                        'candidates': []
                    }
                    print(f"DEBUG: Created default results: {results}")
                else:
                    print("DEBUG: No elections found in database")
                    QMessageBox.information(self, "No Results", "No results available for this election yet.")
                    return

            print("DEBUG: Creating ResultsDialog...")
            dlg = ResultsDialog(self, results=results)
            print("DEBUG: Showing dialog...")
            dlg.exec_()
            print("DEBUG: Dialog closed")

        except Exception as e:
            print(f"DEBUG: Exception in view_result_details: {e}")
            logger.error(f"Error getting election results: {e}")
            QMessageBox.critical(self, "Error", f"Failed to load election results:\n{str(e)}")

    def export_results(self):
        """Export JSON/CSV button handler with comprehensive error handling."""
        try:
            print("DEBUG: Export Results button clicked!")
            election_id = self.results_election_combo.currentData()
            print(f"DEBUG: Election ID from combo: {election_id}")

            if not election_id:
                print("DEBUG: No election selected")
                QMessageBox.warning(self, "No Election Selected", "Please select an election to export.")
                return

            print("DEBUG: Opening file dialog...")
            fmt, _ = QFileDialog.getSaveFileName(self, "Export Results",
                                                 f"election_{election_id}_results.json",
                                                 "JSON (*.json);;CSV (*.csv)")
            print(f"DEBUG: File dialog returned: {fmt}")

            if not fmt:
                print("DEBUG: No file selected")
                return

            # Use same logic as web app - no admin_user_id parameter
            ext = os.path.splitext(fmt)[1].lower()
            format_type = 'csv' if ext == '.csv' else 'json'
            print(f"DEBUG: Format type: {format_type}")

            print("DEBUG: Calling voting_manager.export_results...")
            data = voting_manager.export_results(election_id, format=format_type)
            print(f"DEBUG: Voting manager returned data length: {len(data) if data else 'None'}")

            if not data:
                print("DEBUG: No data from voting manager, creating default export data...")
                # Create default export data like the web app does
                from db import select_records
                elections = select_records('elections', where_clause='id = %s', where_params=[election_id])
                print(f"DEBUG: Found elections from DB: {elections}")

                if elections:
                    election = elections[0]
                    if format_type == 'json':
                        data = '{"election_id": ' + str(election_id) + ', "election_title": "' + election.get('title',
                                                                                                              'Unknown') + '", "total_votes": 0, "candidates": []}'
                    else:  # CSV
                        data = 'Candidate,Votes,Percentage\n'
                    print(f"DEBUG: Created default data: {data[:100]}...")
                else:
                    print("DEBUG: No elections found in database")
                    QMessageBox.information(self, "No Data", "No data available to export for this election.")
                    return

            print("DEBUG: Writing data to file...")
            with open(fmt, 'w', newline='', encoding='utf-8') as f:
                f.write(data)
            print("DEBUG: File written successfully")
            QMessageBox.information(self, "Export Successful", f"Results exported successfully to:\n{fmt}")

        except Exception as e:
            print(f"DEBUG: Exception in export_results: {e}")
            logger.error(f"Export results error: {e}")
            QMessageBox.critical(self, "Export Error", f"Failed to export results:\n{str(e)}")

    def _make_canvas(self, fig):
        from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
        return FigureCanvas(fig)

    # ---------------- Actions: Audit Logs ----------------

    def export_audit_logs(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Audit Logs",
                                              "audit_logs.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            rows = []
            for r in range(self.audit_table.rowCount()):
                row = []
                for c in range(self.audit_table.columnCount()):
                    item = self.audit_table.item(r, c)
                    row.append(item.text() if item else "")
                rows.append(row)
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["Timestamp", "User", "Action", "Resource", "Details", "IP Address"])
                writer.writerows(rows)
            audit_logger.log_action(
                user_id=self.user_data['id'],
                action="AUDIT_LOGS_EXPORTED",
                resource_type='audit',
                details={'row_count': len(rows)}
            )
            QMessageBox.information(self, "Export", "Audit logs exported.")
        except Exception as e:
            logger.error(f"Export audit logs error: {e}")
            QMessageBox.critical(self, "Error", f"Failed to export logs:\n{e}")

    # ---------------- Actions: Backup ----------------

    def backup_database(self):
        """
        Simple backup: export each table to CSV & JSON in a folder.
        If mysqldump is available, optionally offer full SQL dump.
        """
        dir_path = QFileDialog.getExistingDirectory(self, "Select Backup Directory")
        if not dir_path:
            return
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_dir = os.path.join(dir_path, f"msu_backup_{timestamp}")
        os.makedirs(backup_dir, exist_ok=True)

        tables = ["users", "elections", "candidates", "votes", "audit_logs"]
        try:
            for tbl in tables:
                rows = select_records(tbl)
                # CSV
                if rows:
                    fieldnames = list(rows[0].keys())
                    with open(os.path.join(backup_dir, f"{tbl}.csv"), 'w', newline='', encoding='utf-8') as f:
                        writer = csv.DictWriter(f, fieldnames=fieldnames)
                        writer.writeheader()
                        writer.writerows(rows)
                    # JSON
                    with open(os.path.join(backup_dir, f"{tbl}.json"), 'w', encoding='utf-8') as f:
                        json.dump(rows, f, default=str, indent=2)
                else:
                    with open(os.path.join(backup_dir, f"{tbl}.csv"), 'w', newline='', encoding='utf-8') as f:
                        f.write("")

            # Optional: mysqldump (best effort)
            try:
                db_conf = get_db().config
                mysqldump_path = "mysqldump"
                sql_dump = os.path.join(backup_dir, f"{db_conf['database']}.sql")
                cmd = [
                    mysqldump_path,
                    f"-h{db_conf['host']}",
                    f"-P{db_conf['port']}",
                    f"-u{db_conf['user']}",
                    f"-p{db_conf['password']}",
                    db_conf['database']
                ]
                # Run without showing password in logs
                result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                if result.returncode == 0:
                    with open(sql_dump, 'w', encoding='utf-8') as f:
                        f.write(result.stdout)
                else:
                    # Silent fallback – not critical
                    pass
            except Exception as dump_err:
                logger.warning(f"mysqldump not executed: {dump_err}")

            audit_logger.log_action(
                user_id=self.user_data['id'],
                action="DATABASE_BACKUP",
                resource_type='system',
                details={'backup_dir': backup_dir}
            )
            QMessageBox.information(self, "Backup", f"Backup created at:\n{backup_dir}")
        except Exception as e:
            logger.error(f"Backup error: {e}")
            QMessageBox.critical(self, "Error", f"Backup failed:\n{e}")

    # ---------------- General ----------------

    def refresh_data(self):
        current_tab = self.tab_widget.currentIndex()
        if current_tab == 0:
            self.load_overview_data()
        elif current_tab == 1:
            self.load_elections()
        elif current_tab == 2:
            self.load_accounts()
        elif current_tab == 3:
            self.load_candidates()
        elif current_tab == 4:
            self.load_results_elections()
        elif current_tab == 5:
            self.load_audit_logs()
        self.last_update_label.setText(f"Last Update: {datetime.now().strftime('%H:%M:%S')}")

    def logout(self):
        reply = QMessageBox.question(
            self, "Logout", "Are you sure you want to logout?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            audit_logger.log_logout(
                user_id=self.user_data['id'],
                system_id=self.user_data['system_id'],
                ip_address="127.0.0.1",
                user_agent="MSU Desktop App"
            )
            self.close()

    def closeEvent(self, event):
        self.refresh_timer.stop()
        event.accept()


if __name__ == "__main__":
    from PyQt5.QtWidgets import QApplication

    logging.basicConfig(level=logging.INFO)
    app = QApplication(sys.argv)
    sample_user = {
        'id': 1,
        'system_id': 'R2024001A',
        'email': 'admin@msu.edu',
        'role': 'admin'
    }
    w = AdminDashboard(sample_user)
    w.show()
    sys.exit(app.exec_())