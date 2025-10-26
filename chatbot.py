import re
from auth import AuthenticationManager
from db import select_records
from votes import voting_manager
from audit import audit_logger

class VotingSystemChatbot:
    def __init__(self, user_context=None):
        self.user_context = user_context or {}

    def answer(self, question):
        q = question.lower()

        # Authentication help
        if "login" in q or "log in" in q:
            return "To log in, enter your System ID and password on the login screen. If you forgot your password, click 'Reset Password'."

        if "register" in q:
            return "Voters can register via the web portal. Admins and candidates are registered by the administrator."

        # Voting help
        if "how do i vote" in q or "cast vote" in q or "vote" in q:
            return "To vote, log in to the voter portal, select an active election, choose a candidate, and submit your vote. You'll receive a confirmation token."

        if "results" in q:
            return "Admins can view election results on their dashboard. Voters see results after the election is completed."

        # Election status
        if "active elections" in q:
            elections = select_records('elections', where_clause="status = 'active'")
            if elections:
                return f"There are {len(elections)} active elections. Visit the dashboard to see details."
            else:
                return "There are currently no active elections."

        # Candidate application
        if "apply" in q or "candidate" in q:
            return "Candidates can apply for elections through the candidate dashboard under 'Applications'."

        # Reset password
        if "reset password" in q:
            return "Click 'Reset Password' on the login screen, answer your security question, and set a new password."

        # Profile info
        if "my profile" in q or "system id" in q:
            ctx = self.user_context
            return f"Your System ID: {ctx.get('system_id', 'Not logged in')}\nEmail: {ctx.get('email', 'N/A')}\nRole: {ctx.get('role', 'N/A')}"

        # Help
        if "help" in q or "what can you do" in q:
            return (
                "I can assist you with login, registration, voting steps, viewing results, "
                "candidate applications, and system navigation. Ask me anything about the voting system!"
            )

        # Fallback
        return "I'm here to help! Please ask me anything about using, navigating, or troubleshooting the MSU Voting System."

# Example usage:
# chatbot = VotingSystemChatbot(user_context={'system_id': 'R2024001A', 'role': 'admin'})
# print(chatbot.answer("How do I vote?"))