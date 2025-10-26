"""
Authentication module for MSU Voting System.
Handles user authentication, System ID generation, password hashing, and security.
"""

import bcrypt
import random
import string
import hashlib
from datetime import datetime
from db import get_db, insert_record, select_records, update_record
import logging

logger = logging.getLogger(__name__)

class AuthenticationManager:
    """Manages user authentication and security."""
    
    @staticmethod
    def generate_system_id():
        """
        Generate a unique System ID in format R[year][4digits][letter].
        Example: R2024001A, R2024502B
        """
        current_year = datetime.now().year
        
        # Get the last assigned number for this year
        db = get_db()
        query = """
        SELECT system_id FROM users 
        WHERE system_id LIKE %s 
        ORDER BY system_id DESC 
        LIMIT 1
        """
        year_prefix = f"R{current_year}%"
        
        try:
            result = db.execute_query(query, (year_prefix,), fetch_one=True)
            
            if result:
                # Extract the number from the last system ID
                last_id = result['system_id']
                number_part = last_id[5:9]  # Extract 4-digit number
                next_number = int(number_part) + 1
            else:
                next_number = 1
            
            # Generate the System ID
            number_str = f"{next_number:04d}"  # Pad with zeros to 4 digits
            letter = random.choice(string.ascii_uppercase)
            system_id = f"R{current_year}{number_str}{letter}"
            
            return system_id
            
        except Exception as e:
            logger.error(f"Error generating system ID: {e}")
            # Fallback to random generation
            number = random.randint(1, 9999)
            letter = random.choice(string.ascii_uppercase)
            return f"R{current_year}{number:04d}{letter}"
    
    @staticmethod
    def hash_password(password):
        """Hash a password using bcrypt."""
        return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    @staticmethod
    def verify_password(password, hashed_password):
        """Verify a password against its hash."""
        return bcrypt.checkpw(password.encode('utf-8'), hashed_password.encode('utf-8'))
    
    @staticmethod
    def create_user(email, password, role, security_question=None, security_answer=None):
        """
        Create a new user account.
        
        Args:
            email: User's email address
            password: Plain text password
            role: User role (admin, candidate, voter)
            security_question: Security question for password recovery
            security_answer: Answer to security question
        
        Returns:
            dict: Created user data including system_id
        """
        try:
            # Generate unique system ID
            system_id = AuthenticationManager.generate_system_id()
            
            # Hash password and security answer
            password_hash = AuthenticationManager.hash_password(password)
            security_answer_hash = None
            if security_answer:
                security_answer_hash = AuthenticationManager.hash_password(security_answer.lower().strip())
            
            # Prepare user data
            user_data = {
                'system_id': system_id,
                'email': email,
                'password_hash': password_hash,
                'role': role,
                'security_question': security_question,
                'security_answer_hash': security_answer_hash,
                'is_active': True
            }
            
            # Insert user into database
            insert_record('users', user_data)
            
            logger.info(f"User created successfully: {system_id} ({role})")
            
            return {
                'system_id': system_id,
                'email': email,
                'role': role,
                'is_active': True
            }
            
        except Exception as e:
            logger.error(f"Error creating user: {e}")
            raise
    
    @staticmethod
    def authenticate_user(system_id, password):
        """
        Authenticate a user with system ID and password.
        
        Args:
            system_id: User's system ID
            password: Plain text password
        
        Returns:
            dict: User data if authentication successful, None otherwise
        """
        try:
            # Get user from database
            users = select_records(
                'users', 
                where_clause='system_id = %s AND is_active = %s',
                where_params=[system_id, True]
            )
            
            if not users:
                logger.warning(f"Authentication failed: User not found - {system_id}")
                return None
            
            user = users[0]
            
            # Verify password
            if AuthenticationManager.verify_password(password, user['password_hash']):
                logger.info(f"Authentication successful: {system_id}")
                # Remove sensitive data before returning
                user_data = {
                    'id': user['id'],
                    'system_id': user['system_id'],
                    'email': user['email'],
                    'role': user['role'],
                    'is_active': user['is_active']
                }
                return user_data
            else:
                logger.warning(f"Authentication failed: Invalid password - {system_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error during authentication: {e}")
            return None
    
    @staticmethod
    def reset_password(system_id, security_answer, new_password):
        """
        Reset user password using security question.
        
        Args:
            system_id: User's system ID
            security_answer: Answer to security question
            new_password: New password
        
        Returns:
            bool: True if password reset successful
        """
        try:
            # Get user from database
            users = select_records(
                'users', 
                where_clause='system_id = %s AND is_active = %s',
                where_params=[system_id, True]
            )
            
            if not users:
                logger.warning(f"Password reset failed: User not found - {system_id}")
                return False
            
            user = users[0]
            
            # Verify security answer
            if user['security_answer_hash'] and AuthenticationManager.verify_password(
                security_answer.lower().strip(), user['security_answer_hash']
            ):
                # Hash new password
                new_password_hash = AuthenticationManager.hash_password(new_password)
                
                # Update password in database
                update_record(
                    'users',
                    {'password_hash': new_password_hash},
                    'id = %s',
                    [user['id']]
                )
                
                logger.info(f"Password reset successful: {system_id}")
                return True
            else:
                logger.warning(f"Password reset failed: Invalid security answer - {system_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error during password reset: {e}")
            return False
    
    @staticmethod
    def change_password(user_id, current_password, new_password):
        """
        Change user password with current password verification.
        
        Args:
            user_id: User's database ID
            current_password: Current password for verification
            new_password: New password
        
        Returns:
            bool: True if password change successful
        """
        try:
            # Get user from database
            users = select_records(
                'users', 
                where_clause='id = %s AND is_active = %s',
                where_params=[user_id, True]
            )
            
            if not users:
                return False
            
            user = users[0]
            
            # Verify current password
            if AuthenticationManager.verify_password(current_password, user['password_hash']):
                # Hash new password
                new_password_hash = AuthenticationManager.hash_password(new_password)
                
                # Update password in database
                update_record(
                    'users',
                    {'password_hash': new_password_hash},
                    'id = %s',
                    [user_id]
                )
                
                logger.info(f"Password changed successfully for user ID: {user_id}")
                return True
            else:
                logger.warning(f"Password change failed: Invalid current password - User ID: {user_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error during password change: {e}")
            return False
    
    @staticmethod
    def deactivate_user(user_id):
        """Deactivate a user account."""
        try:
            update_record(
                'users',
                {'is_active': False},
                'id = %s',
                [user_id]
            )
            logger.info(f"User deactivated: {user_id}")
            return True
        except Exception as e:
            logger.error(f"Error deactivating user: {e}")
            return False
    
    @staticmethod
    def activate_user(user_id):
        """Activate a user account."""
        try:
            update_record(
                'users',
                {'is_active': True},
                'id = %s',
                [user_id]
            )
            logger.info(f"User activated: {user_id}")
            return True
        except Exception as e:
            logger.error(f"Error activating user: {e}")
            return False
    
    @staticmethod
    def get_user_by_id(user_id):
        """Get user by ID."""
        try:
            users = select_records(
                'users', 
                where_clause='id = %s',
                where_params=[user_id]
            )
            
            if users:
                user = users[0]
                # Remove sensitive data
                return {
                    'id': user['id'],
                    'system_id': user['system_id'],
                    'email': user['email'],
                    'role': user['role'],
                    'is_active': user['is_active'],
                    'created_at': user['created_at']
                }
            return None
        except Exception as e:
            logger.error(f"Error getting user by ID: {e}")
            return None
    
    @staticmethod
    def get_user_by_system_id(system_id):
        """Get user by system ID."""
        try:
            users = select_records(
                'users', 
                where_clause='system_id = %s',
                where_params=[system_id]
            )
            
            if users:
                user = users[0]
                # Remove sensitive data
                return {
                    'id': user['id'],
                    'system_id': user['system_id'],
                    'email': user['email'],
                    'role': user['role'],
                    'is_active': user['is_active'],
                    'created_at': user['created_at']
                }
            return None
        except Exception as e:
            logger.error(f"Error getting user by system ID: {e}")
            return None
    
    @staticmethod
    def get_all_users(role=None):
        """Get all users, optionally filtered by role."""
        try:
            if role:
                users = select_records(
                    'users', 
                    columns='id, system_id, email, role, is_active, created_at',
                    where_clause='role = %s',
                    where_params=[role],
                    order_by='created_at DESC'
                )
            else:
                users = select_records(
                    'users', 
                    columns='id, system_id, email, role, is_active, created_at',
                    order_by='created_at DESC'
                )
            
            return users
        except Exception as e:
            logger.error(f"Error getting users: {e}")
            return []

# Create a global instance
auth_manager = AuthenticationManager()

# Convenience functions
def authenticate(system_id, password):
    """Authenticate a user."""
    return auth_manager.authenticate_user(system_id, password)

def create_user(email, password, role, security_question=None, security_answer=None):
    """Create a new user."""
    return auth_manager.create_user(email, password, role, security_question, security_answer)

def generate_system_id():
    """Generate a new system ID."""
    return auth_manager.generate_system_id()

if __name__ == "__main__":
    # Test authentication functions
    print("Testing System ID generation...")
    for i in range(5):
        print(f"Generated ID: {generate_system_id()}")
    
    print("\nTesting password hashing...")
    password = "test123"
    hashed = AuthenticationManager.hash_password(password)
    print(f"Password: {password}")
    print(f"Hash: {hashed}")
    print(f"Verification: {AuthenticationManager.verify_password(password, hashed)}")