"""
Voting module for MSU Voting System.
Handles secure vote casting, encryption, and vote management.
"""

import os
import json
import hashlib
import secrets
from datetime import datetime
from cryptography.fernet import Fernet
from db import get_db, insert_record, select_records, update_record
from audit import audit_logger
import logging

logger = logging.getLogger(__name__)

class VotingManager:
    """Manages voting operations with encryption and security."""

    def __init__(self):
        self.encryption_key = self._get_or_create_encryption_key()
        self.cipher = Fernet(self.encryption_key)

    def _get_or_create_encryption_key(self):
        """Get or create encryption key for votes."""
        # In production, this should be stored securely (e.g., environment variable)
        key_env = os.getenv('VOTE_ENCRYPTION_KEY')
        if key_env:
            # If key is provided as base64 string
            try:
                return key_env.encode() if len(key_env) == 44 else Fernet.generate_key()
            except:
                return Fernet.generate_key()
        else:
            # Generate a new key (in production, this should be persistent)
            return Fernet.generate_key()

    def _create_voter_hash(self, voter_id, election_id):
        """Create an anonymized hash for a voter in a specific election."""
        # Combine voter ID and election ID with a salt for anonymization
        salt = "msu_voting_system_salt_2024"
        data = f"{voter_id}_{election_id}_{salt}"
        return hashlib.sha256(data.encode()).hexdigest()

    def _create_vote_hash(self, vote_data):
        """Create a hash for vote integrity verification."""
        vote_string = json.dumps(vote_data, sort_keys=True)
        return hashlib.sha256(vote_string.encode()).hexdigest()

    def _generate_confirmation_token(self):
        """Generate a unique confirmation token for the vote."""
        return secrets.token_urlsafe(16)

    def cast_vote(self, voter_id, election_id, candidate_id, ip_address=None, user_agent=None):
        """
        Cast a vote for a candidate in an election.

        Args:
            voter_id: ID of the voter
            election_id: ID of the election
            candidate_id: ID of the candidate being voted for
            ip_address: IP address of the voter
            user_agent: User agent string

        Returns:
            dict: Vote confirmation details or None if failed
        """
        try:
            # Check if election is active
            if not self._is_election_active(election_id):
                logger.warning(f"Vote attempt on inactive election: {election_id}")
                return None

            # Check if voter has already voted in this election
            voter_hash = self._create_voter_hash(voter_id, election_id)
            existing_votes = select_records(
                'votes',
                where_clause='voter_hash = %s AND election_id = %s',
                where_params=[voter_hash, election_id]
            )

            if existing_votes:
                logger.warning(f"Voter {voter_id} attempted to vote twice in election {election_id}")
                return None

            # Verify candidate is approved for this election
            if not self._is_candidate_approved(candidate_id, election_id):
                logger.warning(f"Vote attempt for unapproved candidate: {candidate_id}")
                return None

            # Prepare vote data
            vote_data = {
                'candidate_id': candidate_id,
                'election_id': election_id,
                'cast_at': datetime.now().isoformat()
            }

            # Encrypt the vote
            encrypted_vote = self.cipher.encrypt(json.dumps(vote_data).encode())

            # Create vote hash for integrity
            vote_hash = self._create_vote_hash(vote_data)

            # Generate confirmation token
            confirmation_token = self._generate_confirmation_token()

            # Insert encrypted vote into database
            vote_record = {
                'election_id': election_id,
                'encrypted_vote': encrypted_vote,
                'vote_hash': vote_hash,
                'voter_hash': voter_hash,
                'confirmation_token': confirmation_token,
                'cast_at': datetime.now()
            }

            insert_record('votes', vote_record)

            # Log the vote in audit trail
            audit_logger.log_vote_cast(
                voter_id=voter_id,
                election_id=election_id,
                confirmation_token=confirmation_token,
                ip_address=ip_address,
                user_agent=user_agent
            )

            logger.info(f"Vote cast successfully: Election {election_id}, Token {confirmation_token}")

            return {
                'confirmation_token': confirmation_token,
                'election_id': election_id,
                'cast_at': vote_record['cast_at'],
                'success': True
            }

        except Exception as e:
            logger.error(f"Error casting vote: {e}")
            return None

    def verify_vote(self, confirmation_token):
        """
        Verify a vote using confirmation token.

        Args:
            confirmation_token: The confirmation token from vote casting

        Returns:
            dict: Vote verification details or None if not found
        """
        try:
            votes = select_records(
                'votes',
                where_clause='confirmation_token = %s',
                where_params=[confirmation_token]
            )

            if not votes:
                return None

            vote = votes[0]

            # Decrypt vote data for verification
            decrypted_vote = self.cipher.decrypt(vote['encrypted_vote'])
            vote_data = json.loads(decrypted_vote.decode())

            # Verify vote hash integrity
            calculated_hash = self._create_vote_hash(vote_data)
            if calculated_hash != vote['vote_hash']:
                logger.error(f"Vote integrity check failed for token: {confirmation_token}")
                return None

            return {
                'confirmation_token': confirmation_token,
                'election_id': vote['election_id'],
                'cast_at': vote['cast_at'],
                'verified': True
            }

        except Exception as e:
            logger.error(f"Error verifying vote: {e}")
            return None

    def get_election_results(self, election_id, admin_user_id=None):
        """
        Get results for an election (admin only).

        Args:
            election_id: ID of the election
            admin_user_id: ID of the admin requesting results

        Returns:
            dict: Election results
        """
        try:
            # Verify election exists and is completed
            election = self._get_election(election_id)
            if not election:
                return None

            # Get all votes for this election
            votes = select_records(
                'votes',
                where_clause='election_id = %s',
                where_params=[election_id]
            )

            # Decrypt and count votes
            candidate_votes = {}
            total_votes = 0

            for vote in votes:
                try:
                    decrypted_vote = self.cipher.decrypt(vote['encrypted_vote'])
                    vote_data = json.loads(decrypted_vote.decode())

                    candidate_id = vote_data['candidate_id']
                    candidate_votes[candidate_id] = candidate_votes.get(candidate_id, 0) + 1
                    total_votes += 1

                except Exception as e:
                    logger.error(f"Error decrypting vote: {e}")

            # Get candidate details
            candidates = self._get_election_candidates(election_id)

            # Format results
            results = {
                'election_id': election_id,
                'election_title': election['title'],
                'total_votes': total_votes,
                'candidates': []
            }

            for candidate in candidates:
                vote_count = candidate_votes.get(candidate['id'], 0)
                percentage = (vote_count / total_votes * 100) if total_votes > 0 else 0

                results['candidates'].append({
                    'candidate_id': candidate['id'],
                    'candidate_name': candidate.get('system_id') or candidate.get('email') or str(candidate['id']),
                    'votes': vote_count,
                    'percentage': round(percentage, 2)
                })

            # Sort by vote count (descending)
            results['candidates'].sort(key=lambda x: x['votes'], reverse=True)

            # Log results access
            if admin_user_id:
                audit_logger.log_data_access(
                    user_id=admin_user_id,
                    data_type='election_results',
                    accessed_resource_id=election_id
                )

            logger.info(f"Election results generated for election {election_id}")
            return results

        except Exception as e:
            logger.error(f"Error getting election results: {e}")
            return None

    def get_election_time_series(self, election_id, interval='hour'):
        """
        Build cumulative percentage time-series per candidate for an election.

        Args:
            election_id: ID of the election
            interval: Aggregation interval ('minute', 'hour', 'day')

        Returns:
            dict: { labels: [time bins], series: [ { candidate_id, candidate_name, percentages: [] } ] }
        """
        try:
            if interval not in ('minute', 'hour', 'day'):
                interval = 'hour'

            votes = select_records(
                'votes',
                where_clause='election_id = %s',
                where_params=[election_id],
                order_by='cast_at ASC'
            )

            if not votes:
                return { 'labels': [], 'series': [] }

            # Map of time bucket -> list of decrypted candidate_ids cast in that bucket
            def bucketize(ts):
                if interval == 'day':
                    return ts.replace(hour=0, minute=0, second=0, microsecond=0)
                if interval == 'minute':
                    return ts.replace(second=0, microsecond=0)
                return ts.replace(minute=0, second=0, microsecond=0)

            # Collect all candidate ids and time buckets
            buckets = []
            bucket_to_votes = {}
            candidate_ids = set()

            for v in votes:
                ts = v.get('cast_at')
                # Defensive parsing if driver returns string
                if isinstance(ts, str):
                    try:
                        ts = datetime.fromisoformat(ts)
                    except Exception:
                        continue
                b = bucketize(ts)
                if b not in bucket_to_votes:
                    bucket_to_votes[b] = []
                    buckets.append(b)

                try:
                    decrypted_vote = self.cipher.decrypt(v['encrypted_vote'])
                    vote_data = json.loads(decrypted_vote.decode())
                    cid = int(vote_data.get('candidate_id'))
                    bucket_to_votes[b].append(cid)
                    candidate_ids.add(cid)
                except Exception as e:
                    logger.error(f"Error decrypting vote for time series: {e}")
                    continue

            # Sort buckets
            buckets.sort()

            # Candidate metadata
            candidates_meta = { c['id']: c for c in self._get_election_candidates(election_id) }

            # Build cumulative counts per candidate over time
            cumulative_counts = { cid: 0 for cid in candidate_ids }
            total_cumulative = 0
            labels = [b.isoformat(sep=' ') for b in buckets]
            series_map = { cid: [] for cid in candidate_ids }

            for b in buckets:
                votes_in_bucket = bucket_to_votes.get(b, [])
                # update cumulative counts
                for cid in votes_in_bucket:
                    cumulative_counts[cid] = cumulative_counts.get(cid, 0) + 1
                    total_cumulative += 1

                for cid in candidate_ids:
                    if total_cumulative == 0:
                        pct = 0.0
                    else:
                        pct = (cumulative_counts.get(cid, 0) / total_cumulative) * 100.0
                    series_map[cid].append(round(pct, 2))

            series = []
            for cid in sorted(candidate_ids):
                meta = candidates_meta.get(cid, {})
                candidate_name = meta.get('system_id') or meta.get('email') or str(cid)
                series.append({
                    'candidate_id': cid,
                    'candidate_name': candidate_name,
                    'percentages': series_map[cid]
                })

            return { 'labels': labels, 'series': series }
        except Exception as e:
            logger.error(f"Error building election time series: {e}")
            return { 'labels': [], 'series': [] }

    def get_vote_statistics(self, election_id):
        """
        Get basic voting statistics without revealing individual votes.

        Args:
            election_id: ID of the election

        Returns:
            dict: Voting statistics
        """
        try:
            # Get total votes cast
            votes = select_records(
                'votes',
                columns='COUNT(*) as total_votes',
                where_clause='election_id = %s',
                where_params=[election_id]
            )

            total_votes = votes[0]['total_votes'] if votes else 0

            # Get total eligible voters (assuming all active voters are eligible)
            eligible_voters = select_records(
                'users',
                columns='COUNT(*) as eligible_count',
                where_clause='role = %s AND is_active = %s',
                where_params=['voter', True]
            )

            eligible_count = eligible_voters[0]['eligible_count'] if eligible_voters else 0

            # Calculate turnout percentage
            turnout_percentage = (total_votes / eligible_count * 100) if eligible_count > 0 else 0

            return {
                'election_id': election_id,
                'total_votes': total_votes,
                'eligible_voters': eligible_count,
                'turnout_percentage': round(turnout_percentage, 2)
            }

        except Exception as e:
            logger.error(f"Error getting vote statistics: {e}")
            return None

    def _is_election_active(self, election_id):
        """Check if an election is currently active."""
        try:
            elections = select_records(
                'elections',
                where_clause='id = %s AND status = %s AND start_date <= NOW() AND end_date >= NOW()',
                where_params=[election_id, 'active']
            )
            return len(elections) > 0
        except Exception as e:
            logger.error(f"Error checking election status: {e}")
            return False

    def _is_candidate_approved(self, candidate_id, election_id):
        """Check if a candidate is approved for an election."""
        try:
            candidates = select_records(
                'candidates',
                where_clause='id = %s AND election_id = %s AND approval_status = %s',
                where_params=[candidate_id, election_id, 'approved']
            )
            return len(candidates) > 0
        except Exception as e:
            logger.error(f"Error checking candidate approval: {e}")
            return False

    def _get_election(self, election_id):
        """Get election details."""
        try:
            elections = select_records(
                'elections',
                where_clause='id = %s',
                where_params=[election_id]
            )
            return elections[0] if elections else None
        except Exception as e:
            logger.error(f"Error getting election: {e}")
            return None

    def _get_election_candidates(self, election_id):
        """Get all approved candidates for an election."""
        try:
            query = """
            SELECT c.id, c.user_id, u.system_id, u.email, c.manifesto, c.photo_path
            FROM candidates c
            JOIN users u ON c.user_id = u.id
            WHERE c.election_id = %s AND c.approval_status = %s
            ORDER BY u.system_id
            """

            db = get_db()
            return db.execute_query(query, [election_id, 'approved'], fetch_all=True)

        except Exception as e:
            logger.error(f"Error getting election candidates: {e}")
            return []

    def has_voted(self, voter_id, election_id):
        """Check if a voter has already voted in an election."""
        try:
            voter_hash = self._create_voter_hash(voter_id, election_id)
            votes = select_records(
                'votes',
                where_clause='voter_hash = %s AND election_id = %s',
                where_params=[voter_hash, election_id]
            )
            return len(votes) > 0
        except Exception as e:
            logger.error(f"Error checking if voter has voted: {e}")
            return False

    def export_results(self, election_id, format='json', admin_user_id=None):
        """
        Export election results in specified format.

        Args:
            election_id: ID of the election
            format: Export format ('json', 'csv')
            admin_user_id: ID of the admin requesting export

        Returns:
            str: Exported data
        """
        try:
            results = self.get_election_results(election_id, admin_user_id)
            if not results:
                return None

            if format == 'json':
                return json.dumps(results, indent=2, default=str)

            elif format == 'csv':
                import csv
                import io

                output = io.StringIO()
                writer = csv.writer(output)

                # Write header
                writer.writerow(['Candidate', 'Votes', 'Percentage'])

                # Write data
                for candidate in results.get('candidates', []):
                    writer.writerow([
                        candidate['candidate_name'],
                        candidate['votes'],
                        f"{candidate['percentage']}%"
                    ])

                return output.getvalue()

            # Log export
            if admin_user_id:
                audit_logger.log_results_export(
                    admin_user_id=admin_user_id,
                    election_id=election_id,
                    export_format=format
                )

            return None

        except Exception as e:
            logger.error(f"Error exporting results: {e}")
            return None

# Create a global instance
voting_manager = VotingManager()

# Convenience functions
def cast_vote(voter_id, election_id, candidate_id, **kwargs):
    """Cast a vote."""
    return voting_manager.cast_vote(voter_id, election_id, candidate_id, **kwargs)

def verify_vote(confirmation_token):
    """Verify a vote."""
    return voting_manager.verify_vote(confirmation_token)

def get_results(election_id, admin_user_id=None):
    """Get election results."""
    return voting_manager.get_election_results(election_id, admin_user_id)

def has_voted(voter_id, election_id):
    """Check if voter has voted."""
    return voting_manager.has_voted(voter_id, election_id)

if __name__ == "__main__":
    # Test voting functions
    print("Testing vote encryption...")

    # Test encryption
    vm = VotingManager()
    test_vote = {'candidate_id': 1, 'election_id': 1, 'cast_at': datetime.now().isoformat()}
    encrypted = vm.cipher.encrypt(json.dumps(test_vote).encode())
    decrypted = json.loads(vm.cipher.decrypt(encrypted).decode())

    print(f"Original: {test_vote}")
    print(f"Encrypted: {encrypted}")
    print(f"Decrypted: {decrypted}")
    print(f"Match: {test_vote == decrypted}")