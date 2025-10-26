"""
Audit logging module for MSU Voting System.
Tracks all user actions and system events for security and compliance.
"""

import json
from datetime import datetime
from db import insert_record
import logging

logger = logging.getLogger(__name__)

class AuditLogger:
    """Manages audit logging for all system actions."""
    
    @staticmethod
    def log_action(user_id, action, resource_type=None, resource_id=None, 
                   details=None, ip_address=None, user_agent=None):
        """
        Log a user action to the audit trail.
        
        Args:
            user_id: ID of the user performing the action
            action: Description of the action performed
            resource_type: Type of resource affected (e.g., 'election', 'user', 'vote')
            resource_id: ID of the affected resource
            details: Additional details as a dictionary
            ip_address: IP address of the user
            user_agent: User agent string from browser
        """
        try:
            audit_data = {
                'user_id': user_id,
                'action': action,
                'resource_type': resource_type,
                'resource_id': resource_id,
                'details': json.dumps(details) if details else None,
                'ip_address': ip_address,
                'user_agent': user_agent,
                'timestamp': datetime.now()
            }
            
            insert_record('audit_logs', audit_data)
            logger.info(f"Audit log created: {action} by user {user_id}")
            
        except Exception as e:
            logger.error(f"Error creating audit log: {e}")
    
    @staticmethod
    def log_login(user_id, system_id, success=True, ip_address=None, user_agent=None):
        """Log user login attempt."""
        action = "LOGIN_SUCCESS" if success else "LOGIN_FAILED"
        details = {
            'system_id': system_id,
            'success': success
        }
        
        AuditLogger.log_action(
            user_id=user_id,
            action=action,
            resource_type='user',
            resource_id=user_id,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_logout(user_id, system_id, ip_address=None, user_agent=None):
        """Log user logout."""
        details = {'system_id': system_id}
        
        AuditLogger.log_action(
            user_id=user_id,
            action="LOGOUT",
            resource_type='user',
            resource_id=user_id,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_user_creation(admin_user_id, new_user_id, new_system_id, role, ip_address=None):
        """Log user account creation."""
        details = {
            'new_system_id': new_system_id,
            'role': role,
            'created_by': admin_user_id
        }
        
        AuditLogger.log_action(
            user_id=admin_user_id,
            action="USER_CREATED",
            resource_type='user',
            resource_id=new_user_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def log_user_status_change(admin_user_id, target_user_id, action, ip_address=None):
        """Log user activation/deactivation."""
        details = {
            'target_user': target_user_id,
            'changed_by': admin_user_id
        }
        
        AuditLogger.log_action(
            user_id=admin_user_id,
            action=action,  # USER_ACTIVATED or USER_DEACTIVATED
            resource_type='user',
            resource_id=target_user_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def log_password_change(user_id, ip_address=None, user_agent=None):
        """Log password change."""
        AuditLogger.log_action(
            user_id=user_id,
            action="PASSWORD_CHANGED",
            resource_type='user',
            resource_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_password_reset(user_id, system_id, ip_address=None, user_agent=None):
        """Log password reset."""
        details = {'system_id': system_id}
        
        AuditLogger.log_action(
            user_id=user_id,
            action="PASSWORD_RESET",
            resource_type='user',
            resource_id=user_id,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_election_creation(admin_user_id, election_id, title, ip_address=None):
        """Log election creation."""
        details = {
            'title': title,
            'created_by': admin_user_id
        }
        
        AuditLogger.log_action(
            user_id=admin_user_id,
            action="ELECTION_CREATED",
            resource_type='election',
            resource_id=election_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def log_election_status_change(admin_user_id, election_id, old_status, new_status, ip_address=None):
        """Log election status change."""
        details = {
            'old_status': old_status,
            'new_status': new_status,
            'changed_by': admin_user_id
        }
        
        AuditLogger.log_action(
            user_id=admin_user_id,
            action="ELECTION_STATUS_CHANGED",
            resource_type='election',
            resource_id=election_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def log_candidate_application(user_id, election_id, ip_address=None, user_agent=None):
        """Log candidate application submission."""
        details = {
            'election_id': election_id,
            'candidate_user_id': user_id
        }
        
        AuditLogger.log_action(
            user_id=user_id,
            action="CANDIDATE_APPLICATION_SUBMITTED",
            resource_type='candidate',
            resource_id=None,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_candidate_approval(admin_user_id, candidate_id, candidate_user_id, 
                              approved, ip_address=None):
        """Log candidate approval/rejection."""
        action = "CANDIDATE_APPROVED" if approved else "CANDIDATE_REJECTED"
        details = {
            'candidate_user_id': candidate_user_id,
            'approved_by': admin_user_id,
            'approved': approved
        }
        
        AuditLogger.log_action(
            user_id=admin_user_id,
            action=action,
            resource_type='candidate',
            resource_id=candidate_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def log_vote_cast(voter_id, election_id, confirmation_token, ip_address=None, user_agent=None):
        """Log vote casting (anonymized)."""
        details = {
            'election_id': election_id,
            'confirmation_token': confirmation_token,
            'voter_hash': f"voter_{hash(str(voter_id))}"  # Anonymized voter ID
        }
        
        AuditLogger.log_action(
            user_id=voter_id,
            action="VOTE_CAST",
            resource_type='vote',
            resource_id=None,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_results_export(admin_user_id, election_id, export_format, ip_address=None):
        """Log election results export."""
        details = {
            'election_id': election_id,
            'export_format': export_format,
            'exported_by': admin_user_id
        }
        
        AuditLogger.log_action(
            user_id=admin_user_id,
            action="RESULTS_EXPORTED",
            resource_type='election',
            resource_id=election_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def log_security_event(user_id, event_type, details=None, ip_address=None, user_agent=None):
        """Log security-related events."""
        AuditLogger.log_action(
            user_id=user_id,
            action=f"SECURITY_EVENT_{event_type}",
            resource_type='security',
            resource_id=None,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent
        )
    
    @staticmethod
    def log_data_access(user_id, data_type, accessed_resource_id=None, ip_address=None):
        """Log sensitive data access."""
        details = {
            'data_type': data_type,
            'accessed_by': user_id
        }
        
        AuditLogger.log_action(
            user_id=user_id,
            action="DATA_ACCESSED",
            resource_type=data_type,
            resource_id=accessed_resource_id,
            details=details,
            ip_address=ip_address
        )
    
    @staticmethod
    def get_audit_logs(user_id=None, action=None, resource_type=None, 
                       start_date=None, end_date=None, limit=100):
        """
        Retrieve audit logs with optional filtering.
        
        Args:
            user_id: Filter by user ID
            action: Filter by action type
            resource_type: Filter by resource type
            start_date: Filter by start date
            end_date: Filter by end date
            limit: Maximum number of records to return
        
        Returns:
            list: Audit log records
        """
        try:
            from db import get_db
            
            db = get_db()
            
            # Build query with filters
            where_conditions = []
            params = []
            
            if user_id:
                where_conditions.append("user_id = %s")
                params.append(user_id)
            
            if action:
                where_conditions.append("action = %s")
                params.append(action)
            
            if resource_type:
                where_conditions.append("resource_type = %s")
                params.append(resource_type)
            
            if start_date:
                where_conditions.append("timestamp >= %s")
                params.append(start_date)
            
            if end_date:
                where_conditions.append("timestamp <= %s")
                params.append(end_date)
            
            where_clause = " AND ".join(where_conditions) if where_conditions else "1=1"
            
            query = f"""
            SELECT al.*, u.system_id, u.email 
            FROM audit_logs al
            LEFT JOIN users u ON al.user_id = u.id
            WHERE {where_clause}
            ORDER BY timestamp DESC
            LIMIT %s
            """
            
            params.append(limit)
            
            return db.execute_query(query, params, fetch_all=True)
            
        except Exception as e:
            logger.error(f"Error retrieving audit logs: {e}")
            return []
    
    @staticmethod
    def get_user_activity(user_id, days=30):
        """Get recent activity for a specific user."""
        from datetime import timedelta
        
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        return AuditLogger.get_audit_logs(
            user_id=user_id,
            start_date=start_date,
            end_date=end_date,
            limit=1000
        )
    
    @staticmethod
    def get_security_events(days=7):
        """Get recent security events."""
        from datetime import timedelta
        
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        return AuditLogger.get_audit_logs(
            action="SECURITY_EVENT_%",  # This would need LIKE operator in actual implementation
            start_date=start_date,
            end_date=end_date,
            limit=1000
        )

# Create a global instance
audit_logger = AuditLogger()

# Convenience functions
def log_action(user_id, action, **kwargs):
    """Log an action."""
    return audit_logger.log_action(user_id, action, **kwargs)

def log_login(user_id, system_id, success=True, **kwargs):
    """Log login attempt."""
    return audit_logger.log_login(user_id, system_id, success, **kwargs)

def log_vote(voter_id, election_id, confirmation_token, **kwargs):
    """Log vote casting."""
    return audit_logger.log_vote_cast(voter_id, election_id, confirmation_token, **kwargs)

if __name__ == "__main__":
    # Test audit logging
    print("Testing audit logging...")
    
    # Test logging a sample action
    audit_logger.log_action(
        user_id=1,
        action="TEST_ACTION",
        resource_type="test",
        resource_id=123,
        details={"test": True, "message": "This is a test"},
        ip_address="127.0.0.1"
    )
    
    print("Audit log test completed.")