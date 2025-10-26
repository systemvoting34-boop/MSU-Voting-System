"""
Main application launcher for MSU Voting System desktop application.
Handles application initialization, login flow, and dashboard routing.
"""

import sys
import os
from PyQt5.QtWidgets import QApplication, QMessageBox, QSplashScreen
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPixmap, QFont, QIcon
import logging
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('msu_voting.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

class MSUVotingApp:
    """Main application class for MSU Voting System."""
    
    def __init__(self):
        self.app = None
        self.login_window = None
        self.admin_dashboard = None
        self.candidate_dashboard = None
        self.current_user = None
        
    def initialize(self):
        """Initialize the application."""
        try:
            # Load environment variables
            load_dotenv()
            
            # Create QApplication
            self.app = QApplication(sys.argv)
            self.app.setApplicationName("MSU Voting System")
            self.app.setApplicationVersion("1.0")
            self.app.setOrganizationName("MSU")
            self.app.setWindowIcon(QIcon("msu logo.png"))
            # Set application icon (if available)
           #self.app.setWindowIcon(QIcon("msu logo.png")

            # Show splash screen
            self.show_splash_screen()
            
            # Initialize database connection
            self.initialize_database()
            
            # Show login window
            QTimer.singleShot(2000, self.show_login)  # Show login after 2 seconds
            
            logger.info("MSU Voting System initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error initializing application: {e}")
            self.show_error("Initialization Error", 
                           f"Failed to initialize application: {e}")
            return False
    
    def show_splash_screen(self):
        """Show the splash screen."""
        try:
            # Create splash screen
            splash_pixmap = QPixmap(400, 300)
            splash_pixmap.fill(Qt.white)
            
            self.splash = QSplashScreen(splash_pixmap)
            self.splash.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.SplashScreen)
            
            # Add text to splash screen
            self.splash.showMessage(
                "MSU Voting System\nLoading...",
                Qt.AlignCenter | Qt.AlignBottom,
                Qt.black
            )
            
            self.splash.show()
            self.app.processEvents()
            
        except Exception as e:
            logger.error(f"Error showing splash screen: {e}")
    
    def initialize_database(self):
        """Initialize database connection and schema."""
        try:
            from db import test_db_connection, init_db
            
            self.splash.showMessage(
                "MSU Voting System\nConnecting to database...",
                Qt.AlignCenter | Qt.AlignBottom,
                Qt.black
            )
            self.app.processEvents()
            
            # Test database connection
            if not test_db_connection():
                raise Exception("Unable to connect to database")
            
            # Initialize database schema
            init_db()
            
            logger.info("Database initialized successfully")
            
        except Exception as e:
            logger.error(f"Database initialization error: {e}")
            self.splash.close()
            self.show_error("Database Error", 
                           f"Failed to connect to database: {e}\n\n"
                           "Please check your database configuration in .env file.")
            sys.exit(1)
    
    def show_login(self):
        """Show the login window."""
        try:
            self.splash.close()
            
            from login import LoginWindow
            
            self.login_window = LoginWindow()
            
            # Connect login signals
            self.login_window.admin_login.connect(self.handle_admin_login)
            self.login_window.candidate_login.connect(self.handle_candidate_login)
            
            self.login_window.show()
            
            logger.info("Login window displayed")
            
        except Exception as e:
            logger.error(f"Error showing login window: {e}")
            self.show_error("Login Error", f"Failed to show login window: {e}")
    
    def handle_admin_login(self, user_data):
        """Handle successful admin login."""
        try:
            logger.info(f"Admin login successful: {user_data['system_id']}")
            
            self.current_user = user_data
            
            # Import and create admin dashboard
            from admin_dashboard import AdminDashboard
            
            self.admin_dashboard = AdminDashboard(user_data)
            self.admin_dashboard.show()
            
            # Close login window
            if self.login_window:
                self.login_window.close()
                self.login_window = None
            
            logger.info("Admin dashboard opened")
            
        except Exception as e:
            logger.error(f"Error opening admin dashboard: {e}")
            self.show_error("Dashboard Error", f"Failed to open admin dashboard: {e}")
    
    def handle_candidate_login(self, user_data):
        """Handle successful candidate login."""
        try:
            logger.info(f"Candidate login successful: {user_data['system_id']}")
            
            self.current_user = user_data
            
            # Import and create candidate dashboard
            from candidate_dashboard import CandidateDashboard
            
            self.candidate_dashboard = CandidateDashboard(user_data)
            self.candidate_dashboard.show()
            
            # Close login window
            if self.login_window:
                self.login_window.close()
                self.login_window = None
            
            logger.info("Candidate dashboard opened")
            
        except Exception as e:
            logger.error(f"Error opening candidate dashboard: {e}")
            self.show_error("Dashboard Error", f"Failed to open candidate dashboard: {e}")
    
    def show_error(self, title, message):
        """Show error message."""
        if self.app:
            msg_box = QMessageBox()
            msg_box.setIcon(QMessageBox.Critical)
            msg_box.setWindowTitle(title)
            msg_box.setText(message)
            msg_box.setStandardButtons(QMessageBox.Ok)
            msg_box.exec_()
        else:
            print(f"ERROR - {title}: {message}")
    
    def run(self):
        """Run the application."""
        if self.app:
            return self.app.exec_()
        return 1

def check_requirements():
    """Check if all required packages are installed."""
    required_packages = [
        'PyQt5',
        'mysql.connector',
        'bcrypt',
        'cryptography',
        'python-dotenv'
    ]
    
    missing_packages = []
    
    for package in required_packages:
        try:
            if package == 'mysql.connector':
                import mysql.connector
            elif package == 'python-dotenv':
                import dotenv
            else:
                __import__(package)
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print("ERROR: Missing required packages:")
        for package in missing_packages:
            print(f"  - {package}")
        print("\nPlease install missing packages using:")
        print("  pip install -r requirements.txt")
        return False
    
    return True

def check_environment():
    """Check environment configuration."""
    env_file = '.env'
    
    if not os.path.exists(env_file):
        print("WARNING: .env file not found.")
        print("Please copy .env to .env and configure your settings.")
        
        # Create a basic .env file
        try:
            with open('.env', 'w') as f:
                f.write("""# MSU Voting System Configuration
DATABASE_HOST=localhost
DATABASE_PORT=3306
DATABASE_NAME=msu_voting
DATABASE_USER=root
DATABASE_PASSWORD=king11wayne

# Encryption key for votes (generate a new one for production)
VOTE_ENCRYPTION_KEY=tuz0RzT4ThjcwcGUULymOhA0RKBDNZotrnPhnmk2NKU=

# JWT Secret for web sessions
JWT_SECRET_KEY=cTAzyGrasFkOjwTm3LjASrhWKXb1ZCnSsH-dhaMk1Nw

# Flask configuration
FLASK_SECRET_KEY=jCYrPYLsWQ71GaG3-KlcAV3GId5VAW0HnoakG8sIM0Q
FLASK_DEBUG=True
""")
            print("Created basic .env file. Please update with your configuration.")
        except Exception as e:
            print(f"Error creating .env file: {e}")
            return False
    
    return True

def main():
    """Main entry point."""

    print("MSU Voting System - Desktop Application")
    print("=" * 50)
    
    # Check requirements
    if not check_requirements():
        print("\nExiting due to missing requirements.")
        return 1
    
    # Check environment
    if not check_environment():
        print("\nExiting due to environment configuration issues.")
        return 1
    
    try:
        # Create and run application
        app = MSUVotingApp()
        
        if app.initialize():
            print("Application initialized successfully.")
            return app.run()
        else:
            print("Failed to initialize application.")
            return 1
            
    except KeyboardInterrupt:
        print("\nApplication interrupted by user.")
        return 0
    except Exception as e:
        print(f"Unexpected error: {e}")
        logger.error(f"Unexpected error in main: {e}", exc_info=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())