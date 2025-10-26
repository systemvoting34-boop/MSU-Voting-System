"""
Login window for MSU Voting System desktop application.
Handles user authentication and redirects to appropriate dashboards.
Supports both legacy 9-char IDs (R + YYYY + 3digits + Letter) and new 10-char IDs
(R + YYYY + 4digits + Letter). Examples: R2024001A (9), R20240001A (10)
"""

import sys
import re
import logging
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel,
    QLineEdit, QPushButton, QMessageBox, QFrame, QComboBox
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont

from auth import authenticate
from audit import audit_logger

logger = logging.getLogger(__name__)


class LoginWindow(QMainWindow):
    """Main login window for the MSU Voting System."""

    # Signals for successful login
    admin_login = pyqtSignal(dict)
    candidate_login = pyqtSignal(dict)

    LEGACY_9_PATTERN = re.compile(r'^R\d{4}\d{3}[A-Z]$')     # R + YYYY + 3 digits + Letter
    STANDARD_10_PATTERN = re.compile(r'^R\d{4}\d{4}[A-Z]$')  # R + YYYY + 4 digits + Letter

    def __init__(self):
        super().__init__()
        self.user_data = None
        self.init_ui()
        self.setup_styles()

    # ------------- UI Construction -------------

    def init_ui(self):
        self.setWindowTitle("MSU Voting System - Login")
        self.setFixedSize(500, 650)
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint | Qt.WindowMinimizeButtonHint)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(20)
        main_layout.setContentsMargins(30, 30, 30, 30)

        self.create_header(main_layout)
        main_layout.addStretch(1)
        self.create_login_form(main_layout)
        main_layout.addStretch(1)
        self.create_footer(main_layout)

        self.center_window()

    def create_header(self, parent_layout):
        header_frame = QFrame()
        header_frame.setObjectName("headerFrame")
        header_layout = QVBoxLayout(header_frame)
        header_layout.setAlignment(Qt.AlignCenter)
        header_layout.setSpacing(15)

        logo_label = QLabel("🗳️")
        logo_label.setObjectName("logoLabel")
        logo_label.setAlignment(Qt.AlignCenter)
        logo_label.setFont(QFont("Arial", 60, QFont.Bold))

        title_label = QLabel("MSU Voting System")
        title_label.setObjectName("titleLabel")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("Arial", 20, QFont.Bold))

        subtitle_label = QLabel("Secure Digital Elections")
        subtitle_label.setObjectName("subtitleLabel")
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setFont(QFont("Arial", 10))

        header_layout.addWidget(logo_label)
        header_layout.addWidget(title_label)
        header_layout.addWidget(subtitle_label)
        parent_layout.addWidget(header_frame)

    def create_login_form(self, parent_layout):
        form_frame = QFrame()
        form_frame.setObjectName("formFrame")
        form_layout = QVBoxLayout(form_frame)
        form_layout.setSpacing(40)
        form_layout.setContentsMargins(30, 30, 30, 30)

        label_font = QFont("Arial", 16, QFont.Bold)
        entry_font = QFont("Arial", 18)
        button_font = QFont("Arial", 18, QFont.Bold)

        # System ID
        system_id_label = QLabel("System ID:")
        system_id_label.setObjectName("inputLabel")
        system_id_label.setFont(label_font)

        self.system_id_input = QLineEdit()
        self.system_id_input.setObjectName("inputField")
        self.system_id_input.setPlaceholderText("e.g., R2024001A or R20240001A")
        self.system_id_input.setMaxLength(11)  # a bit more to allow accidental paste; we will trim
        self.system_id_input.setFont(entry_font)
        self.system_id_input.setMinimumHeight(40)

        # Password
        password_label = QLabel("Password:")
        password_label.setObjectName("inputLabel")
        password_label.setFont(label_font)

        self.password_input = QLineEdit()
        self.password_input.setObjectName("inputField")
        self.password_input.setPlaceholderText("Enter your password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setFont(entry_font)
        self.password_input.setMinimumHeight(40)

        self.password_input.returnPressed.connect(self.login)
        self.system_id_input.returnPressed.connect(self.password_input.setFocus)

        # Login type (role gate)
        type_label = QLabel("Login Type:")
        type_label.setObjectName("inputLabel")
        type_label.setFont(label_font)

        self.user_type_combo = QComboBox()
        self.user_type_combo.setObjectName("comboBox")
        self.user_type_combo.addItems(["Admin", "Candidate"])
        self.user_type_combo.setCurrentText("Admin")
        self.user_type_combo.setFont(entry_font)
        self.user_type_combo.setMinimumHeight(40)

        # Buttons
        self.login_button = QPushButton("Login")
        self.login_button.setObjectName("loginButton")
        self.login_button.setFont(button_font)
        self.login_button.setMinimumHeight(50)
        self.login_button.clicked.connect(self.login)

        self.reset_button = QPushButton("Reset Password")
        self.reset_button.setObjectName("resetButton")
        self.reset_button.setFont(QFont("Arial", 16))
        self.reset_button.setMinimumHeight(45)
        self.reset_button.clicked.connect(self.show_reset_dialog)

        # Assemble
        form_layout.addWidget(system_id_label)
        form_layout.addWidget(self.system_id_input)
        form_layout.addWidget(password_label)
        form_layout.addWidget(self.password_input)
        form_layout.addWidget(type_label)
        form_layout.addWidget(self.user_type_combo)
        form_layout.addSpacing(10)
        form_layout.addWidget(self.login_button)
        form_layout.addWidget(self.reset_button)

        parent_layout.addWidget(form_frame)

    def create_footer(self, parent_layout):
        footer_frame = QFrame()
        footer_frame.setObjectName("footerFrame")
        footer_layout = QVBoxLayout(footer_frame)
        footer_layout.setAlignment(Qt.AlignCenter)

        version_label = QLabel("Version 1.0")
        version_label.setObjectName("versionLabel")
        version_label.setAlignment(Qt.AlignCenter)
        version_label.setFont(QFont("Arial", 14))

        note_label = QLabel("Voters: Use the web portal to cast your votes")
        note_label.setObjectName("noteLabel")
        note_label.setAlignment(Qt.AlignCenter)
        note_label.setFont(QFont("Arial", 10))

        footer_layout.addWidget(version_label)
        footer_layout.addWidget(note_label)
        parent_layout.addWidget(footer_frame)

    # ------------- Styles -------------

    def setup_styles(self):
        self.setStyleSheet("""
            QMainWindow {
                background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                           stop: 0 #f0f8ff, stop: 1 #e6f3ff);
            }
            #headerFrame {
                background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                           stop: 0 #ffffff, stop: 1 #f8f9fa);
                border: 2px solid #dee2e6;
                border-radius: 15px;
                padding: 20px;
            }
            #titleLabel { color: #2c3e50; }
            #subtitleLabel { color: #6c757d; }
            #formFrame {
                background: white;
                border: 2px solid #dee2e6;
                border-radius: 15px;
                padding: 30px;
            }
            #inputLabel {
                color: #495057;
                margin-bottom: 5px;
            }
            #inputField, #comboBox {
                padding: 12px;
                border: 2px solid #ced4da;
                border-radius: 8px;
                font-size: 18px;
                background: #f8f9fa;
            }
            #inputField:focus, #comboBox:focus {
                border-color: #007bff;
                background: white;
            }
            #loginButton {
                background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                           stop: 0 #007bff, stop: 1 #0056b3);
                color: white;
                border: none;
                border-radius: 8px;
                padding: 15px;
                font-size: 20px;
            }
            #loginButton:hover {
                background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
                                           stop: 0 #0056b3, stop: 1 #004085);
            }
            #loginButton:pressed { background: #004085; }
            #resetButton {
                background: transparent;
                color: #6c757d;
                border: 1px solid #ced4da;
                border-radius: 8px;
                padding: 50px;
                font-size: 16px;
            }
            #resetButton:hover {
                background: #f8f9fa;
                color: #495057;
            }
            #footerFrame { background: transparent; }
            #versionLabel, #noteLabel { color: #6c757d; }
        """)

    # ------------- Helpers -------------

    def center_window(self):
        screen = QApplication.desktop().screenGeometry()
        window = self.geometry()
        x = (screen.width() - window.width()) // 2
        y = (screen.height() - window.height()) // 2
        self.move(x, y)

    # ------------- Login Logic -------------

    def login(self):
        system_id = self.system_id_input.text().strip().upper()
        # Trim accidental extra whitespace or characters beyond 10
        if len(system_id) > 10:
            system_id = system_id[:10]

        password = self.password_input.text()

        if not system_id or not password:
            self.show_error("Please enter both System ID and password.")
            return

        if not self.validate_system_id_format(system_id):
            self.show_error(
                "Invalid System ID format.\n"
                "Accepted examples:\n  - 9-char legacy: R2024001A\n  - 10-char: R20240001A"
            )
            return

        try:
            self.login_button.setEnabled(False)
            self.login_button.setText("Authenticating...")

            user_data = authenticate(system_id, password)

            if user_data:
                user_role = user_data['role']
                if user_role not in ['admin', 'candidate']:
                    self.show_error("This login is for Admin and Candidate users only.\nVoters should use the web portal.")
                    return

                audit_logger.log_login(
                    user_id=user_data['id'],
                    system_id=system_id,
                    success=True,
                    ip_address="127.0.0.1",
                    user_agent="MSU Desktop App"
                )

                self.user_data = user_data
                self.show_success(f"Welcome, {user_role.title()}!")

                if user_role == 'admin':
                    self.admin_login.emit(user_data)
                elif user_role == 'candidate':
                    self.candidate_login.emit(user_data)

                self.close()
            else:
                audit_logger.log_login(
                    user_id=None,
                    system_id=system_id,
                    success=False,
                    ip_address="127.0.0.1",
                    user_agent="MSU Desktop App"
                )
                self.show_error("Invalid System ID or password.")
        except Exception as e:
            logger.error(f"Login error: {e}")
            self.show_error("An error occurred during login. Please try again.")
        finally:
            self.login_button.setEnabled(True)
            self.login_button.setText("Login")

    def validate_system_id_format(self, system_id):
        """
        Accept BOTH:
        - Legacy 9-char: R + YYYY + 3digits + Letter  (e.g., R2024001A)
        - Standard 10-char: R + YYYY + 4digits + Letter (e.g., R20240001A)
        """
        if self.STANDARD_10_PATTERN.match(system_id):
            return True
        if self.LEGACY_9_PATTERN.match(system_id):
            return True
        return False

    # ------------- Dialog Helpers -------------

    def show_reset_dialog(self):
        try:
            from password_reset_dialog import PasswordResetDialog
            reset_dialog = PasswordResetDialog(self)
            reset_dialog.exec_()
        except ImportError:
            self.show_info("Password reset feature will be available in the web portal.")
        except Exception as e:
            logger.error(f"Error showing password reset dialog: {e}")
            self.show_error(f"Failed to show password reset dialog:\n{e}")

    def show_error(self, message):
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Critical)
        msg_box.setWindowTitle("Login Error")
        msg_box.setText(message)
        msg_box.setStandardButtons(QMessageBox.Ok)
        msg_box.exec_()

    def show_success(self, message):
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Information)
        msg_box.setWindowTitle("Login Successful")
        msg_box.setText(message)
        msg_box.setStandardButtons(QMessageBox.Ok)
        msg_box.exec_()

    def show_info(self, message):
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Information)
        msg_box.setWindowTitle("Information")
        msg_box.setText(message)
        msg_box.setStandardButtons(QMessageBox.Ok)
        msg_box.exec_()

    # ------------- Keyboard Navigation -------------

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if self.system_id_input.hasFocus():
                self.password_input.setFocus()
            elif self.password_input.hasFocus():
                self.login()
        super().keyPressEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MSU Voting System")
    app.setApplicationVersion("1.0")
    app.setOrganizationName("MSU")
    login_window = LoginWindow()
    login_window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())