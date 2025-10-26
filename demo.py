#!/usr/bin/env python3
"""
MSU Voting System - Interactive Demo
This script provides a demonstration of the system's core features without requiring
database setup or GUI components.
"""

import os
import sys
import json
import random
from datetime import datetime, timedelta

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

class VotingSystemDemo:
    """Interactive demonstration of the MSU Voting System."""
    
    def __init__(self):
        self.users = {}
        self.elections = {}
        self.candidates = {}
        self.votes = {}
        self.audit_logs = []
        self.current_user = None
        
        # Initialize demo data
        self.setup_demo_data()
    
    def setup_demo_data(self):
        """Set up initial demo data."""
        import bcrypt
        
        # Create demo users
        self.users = {
            'R2024001A': {
                'id': 1,
                'system_id': 'R2024001A',
                'email': 'admin@msu.edu',
                'role': 'admin',
                'password_hash': bcrypt.hashpw('admin123'.encode(), bcrypt.gensalt()).decode(),
                'is_active': True
            },
            'R2024002B': {
                'id': 2,
                'system_id': 'R2024002B',
                'email': 'candidate1@msu.edu',
                'role': 'candidate',
                'password_hash': bcrypt.hashpw('candidate123'.encode(), bcrypt.gensalt()).decode(),
                'is_active': True
            },
            'R2024003C': {
                'id': 3,
                'system_id': 'R2024003C',
                'email': 'voter1@msu.edu',
                'role': 'voter',
                'password_hash': bcrypt.hashpw('voter123'.encode(), bcrypt.gensalt()).decode(),
                'is_active': True
            }
        }
        
        # Create demo election
        self.elections = {
            1: {
                'id': 1,
                'title': 'Student Council President Election 2024',
                'description': 'Election for the position of Student Council President',
                'start_date': datetime.now() - timedelta(days=1),
                'end_date': datetime.now() + timedelta(days=7),
                'status': 'active',
                'created_by': 1
            }
        }
        
        # Create demo candidate
        self.candidates = {
            1: {
                'id': 1,
                'user_id': 2,
                'election_id': 1,
                'manifesto': 'I pledge to improve student life through better facilities, more events, and stronger representation.',
                'approval_status': 'approved',
                'approved_by': 1
            }
        }
    
    def authenticate(self, system_id, password):
        """Authenticate a user."""
        import bcrypt
        
        user = self.users.get(system_id)
        if not user:
            return None
        
        if bcrypt.checkpw(password.encode(), user['password_hash'].encode()):
            return user
        
        return None
    
    def log_action(self, action, details=None):
        """Log an action for audit trail."""
        entry = {
            'id': len(self.audit_logs) + 1,
            'user_id': self.current_user['id'] if self.current_user else None,
            'action': action,
            'details': details or {},
            'timestamp': datetime.now(),
            'ip_address': '127.0.0.1'
        }
        self.audit_logs.append(entry)
    
    def encrypt_vote(self, vote_data):
        """Encrypt vote data."""
        from cryptography.fernet import Fernet
        
        key = Fernet.generate_key()
        cipher = Fernet(key)
        
        vote_json = json.dumps(vote_data)
        encrypted = cipher.encrypt(vote_json.encode())
        
        return encrypted, key
    
    def cast_vote(self, voter_id, election_id, candidate_id):
        """Cast a vote."""
        import secrets
        
        # Check if already voted
        voter_key = f"{voter_id}_{election_id}"
        if voter_key in self.votes:
            return None, "You have already voted in this election"
        
        # Prepare vote data
        vote_data = {
            'candidate_id': candidate_id,
            'election_id': election_id,
            'cast_at': datetime.now().isoformat()
        }
        
        # Encrypt vote
        encrypted_vote, encryption_key = self.encrypt_vote(vote_data)
        confirmation_token = secrets.token_urlsafe(16)
        
        # Store vote
        self.votes[voter_key] = {
            'encrypted_vote': encrypted_vote,
            'encryption_key': encryption_key,
            'confirmation_token': confirmation_token,
            'cast_at': datetime.now()
        }
        
        # Log the action
        self.log_action('VOTE_CAST', {
            'election_id': election_id,
            'confirmation_token': confirmation_token
        })
        
        return confirmation_token, "Vote cast successfully"
    
    def get_election_results(self, election_id):
        """Get results for an election."""
        results = {}
        total_votes = 0
        
        for vote_key, vote_data in self.votes.items():
            if vote_key.endswith(f"_{election_id}"):
                # Decrypt vote
                from cryptography.fernet import Fernet
                cipher = Fernet(vote_data['encryption_key'])
                decrypted_data = json.loads(cipher.decrypt(vote_data['encrypted_vote']).decode())
                
                candidate_id = decrypted_data['candidate_id']
                results[candidate_id] = results.get(candidate_id, 0) + 1
                total_votes += 1
        
        return results, total_votes
    
    def show_main_menu(self):
        """Show main menu."""
        print("\n" + "="*60)
        print("🗳️  MSU Voting System - Interactive Demo")
        print("="*60)
        
        if self.current_user:
            print(f"👤 Logged in as: {self.current_user['system_id']} ({self.current_user['role']})")
        
        print("\n📋 Available Actions:")
        print("1. Login")
        print("2. View Elections")
        print("3. Cast Vote (Voter only)")
        print("4. View Results (Admin only)")
        print("5. View Audit Logs (Admin only)")
        print("6. System Statistics")
        print("7. Demo User Accounts")
        print("8. Test Core Functions")
        print("9. Logout") if self.current_user else None
        print("0. Exit")
        
        return input("\n🎯 Select an option: ").strip()
    
    def login_menu(self):
        """Handle login."""
        print("\n🔐 Login to MSU Voting System")
        print("-" * 30)
        
        system_id = input("System ID: ").strip().upper()
        password = input("Password: ").strip()
        
        user = self.authenticate(system_id, password)
        if user:
            self.current_user = user
            self.log_action('LOGIN_SUCCESS')
            print(f"✅ Login successful! Welcome, {user['role']} {system_id}")
        else:
            print("❌ Invalid credentials")
    
    def view_elections(self):
        """Show available elections."""
        print("\n📊 Available Elections")
        print("-" * 30)
        
        for election_id, election in self.elections.items():
            status = "🟢 Active" if election['status'] == 'active' else "🔴 Inactive"
            print(f"\nElection ID: {election_id}")
            print(f"Title: {election['title']}")
            print(f"Description: {election['description']}")
            print(f"Status: {status}")
            print(f"Start: {election['start_date'].strftime('%Y-%m-%d %H:%M')}")
            print(f"End: {election['end_date'].strftime('%Y-%m-%d %H:%M')}")
            
            # Show candidates
            candidates = [c for c in self.candidates.values() if c['election_id'] == election_id]
            print(f"Candidates: {len(candidates)}")
            for candidate in candidates:
                candidate_user = next(u for u in self.users.values() if u['id'] == candidate['user_id'])
                print(f"  - {candidate_user['system_id']}: {candidate['manifesto'][:60]}...")
    
    def cast_vote_menu(self):
        """Handle vote casting."""
        if not self.current_user or self.current_user['role'] != 'voter':
            print("❌ Only voters can cast votes")
            return
        
        print("\n🗳️ Cast Your Vote")
        print("-" * 20)
        
        # Show active elections
        active_elections = [e for e in self.elections.values() if e['status'] == 'active']
        if not active_elections:
            print("❌ No active elections")
            return
        
        print("Active Elections:")
        for election in active_elections:
            print(f"{election['id']}. {election['title']}")
        
        try:
            election_id = int(input("Select election ID: "))
            if election_id not in [e['id'] for e in active_elections]:
                print("❌ Invalid election ID")
                return
            
            # Show candidates
            candidates = [c for c in self.candidates.values() if c['election_id'] == election_id]
            print("\nCandidates:")
            for candidate in candidates:
                candidate_user = next(u for u in self.users.values() if u['id'] == candidate['user_id'])
                print(f"{candidate['id']}. {candidate_user['system_id']}")
                print(f"   {candidate['manifesto']}")
            
            candidate_id = int(input("Select candidate ID: "))
            if candidate_id not in [c['id'] for c in candidates]:
                print("❌ Invalid candidate ID")
                return
            
            # Cast vote
            token, message = self.cast_vote(self.current_user['id'], election_id, candidate_id)
            if token:
                print(f"✅ {message}")
                print(f"🎫 Confirmation Token: {token}")
                print("📝 Keep this token for verification")
            else:
                print(f"❌ {message}")
                
        except ValueError:
            print("❌ Invalid input")
    
    def view_results(self):
        """Show election results."""
        if not self.current_user or self.current_user['role'] != 'admin':
            print("❌ Only admins can view results")
            return
        
        print("\n📈 Election Results")
        print("-" * 20)
        
        for election_id, election in self.elections.items():
            print(f"\n🗳️ {election['title']}")
            
            results, total_votes = self.get_election_results(election_id)
            print(f"Total Votes: {total_votes}")
            
            if results:
                for candidate_id, vote_count in results.items():
                    candidate = self.candidates[candidate_id]
                    candidate_user = next(u for u in self.users.values() if u['id'] == candidate['user_id'])
                    percentage = (vote_count / total_votes * 100) if total_votes > 0 else 0
                    print(f"  {candidate_user['system_id']}: {vote_count} votes ({percentage:.1f}%)")
            else:
                print("  No votes cast yet")
    
    def view_audit_logs(self):
        """Show audit logs."""
        if not self.current_user or self.current_user['role'] != 'admin':
            print("❌ Only admins can view audit logs")
            return
        
        print("\n📋 Audit Logs")
        print("-" * 15)
        
        for log in self.audit_logs[-10:]:  # Show last 10 entries
            user = next((u for u in self.users.values() if u['id'] == log['user_id']), None)
            user_id = user['system_id'] if user else 'System'
            timestamp = log['timestamp'].strftime('%Y-%m-%d %H:%M:%S')
            print(f"{timestamp} | {user_id} | {log['action']}")
    
    def show_statistics(self):
        """Show system statistics."""
        print("\n📊 System Statistics")
        print("-" * 20)
        
        total_users = len(self.users)
        admin_count = len([u for u in self.users.values() if u['role'] == 'admin'])
        candidate_count = len([u for u in self.users.values() if u['role'] == 'candidate'])
        voter_count = len([u for u in self.users.values() if u['role'] == 'voter'])
        
        total_elections = len(self.elections)
        active_elections = len([e for e in self.elections.values() if e['status'] == 'active'])
        
        total_votes = len(self.votes)
        total_audit_logs = len(self.audit_logs)
        
        print(f"👥 Users: {total_users} (Admin: {admin_count}, Candidate: {candidate_count}, Voter: {voter_count})")
        print(f"🗳️ Elections: {total_elections} (Active: {active_elections})")
        print(f"✅ Votes Cast: {total_votes}")
        print(f"📋 Audit Entries: {total_audit_logs}")
    
    def show_demo_accounts(self):
        """Show demo account information."""
        print("\n🔑 Demo User Accounts")
        print("-" * 25)
        
        accounts = [
            ("Admin", "R2024001A", "admin123", "Manage elections, view results, audit logs"),
            ("Candidate", "R2024002B", "candidate123", "Submit applications, upload manifesto"),
            ("Voter", "R2024003C", "voter123", "Cast votes, view confirmations")
        ]
        
        for role, system_id, password, capabilities in accounts:
            print(f"\n{role} Account:")
            print(f"  System ID: {system_id}")
            print(f"  Password: {password}")
            print(f"  Capabilities: {capabilities}")
    
    def test_core_functions(self):
        """Test core system functions."""
        print("\n🧪 Testing Core Functions")
        print("-" * 25)
        
        # Test encryption
        from cryptography.fernet import Fernet
        key = Fernet.generate_key()
        cipher = Fernet(key)
        test_data = "Test vote data"
        encrypted = cipher.encrypt(test_data.encode())
        decrypted = cipher.decrypt(encrypted).decode()
        print(f"✅ Encryption: {'✓' if test_data == decrypted else '✗'}")
        
        # Test System ID generation
        import random, string
        year = datetime.now().year
        number = random.randint(1, 9999)
        letter = random.choice(string.ascii_uppercase)
        system_id = f"R{year}{number:04d}{letter}"
        print(f"✅ System ID: {system_id}")
        
        # Test password hashing
        import bcrypt
        password = "test123"
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
        verified = bcrypt.checkpw(password.encode(), hashed)
        print(f"✅ Password Security: {'✓' if verified else '✗'}")
        
        # Test JWT token
        import jwt
        payload = {'user_id': 1, 'role': 'voter'}
        token = jwt.encode(payload, 'secret', algorithm='HS256')
        decoded = jwt.decode(token, 'secret', algorithms=['HS256'])
        print(f"✅ JWT Tokens: {'✓' if payload['user_id'] == decoded['user_id'] else '✗'}")
    
    def logout(self):
        """Logout current user."""
        if self.current_user:
            self.log_action('LOGOUT')
            print(f"👋 Logged out {self.current_user['system_id']}")
            self.current_user = None
        else:
            print("❌ No user logged in")
    
    def run(self):
        """Run the demo."""
        print("🎉 Welcome to the MSU Voting System Demo!")
        print("This demonstration showcases the core functionality without requiring database setup.")
        
        while True:
            choice = self.show_main_menu()
            
            if choice == '1':
                self.login_menu()
            elif choice == '2':
                self.view_elections()
            elif choice == '3':
                self.cast_vote_menu()
            elif choice == '4':
                self.view_results()
            elif choice == '5':
                self.view_audit_logs()
            elif choice == '6':
                self.show_statistics()
            elif choice == '7':
                self.show_demo_accounts()
            elif choice == '8':
                self.test_core_functions()
            elif choice == '9' and self.current_user:
                self.logout()
            elif choice == '0':
                print("\n👋 Thank you for trying the MSU Voting System!")
                print("📖 For full setup instructions, see SETUP.md")
                break
            else:
                print("❌ Invalid option")
            
            input("\n⏵ Press Enter to continue...")

if __name__ == "__main__":
    demo = VotingSystemDemo()
    demo.run()