from flask import Blueprint, render_template, request, session
from chatbot import VotingSystemChatbot

chatbot_bp = Blueprint('chatbot', __name__)

@chatbot_bp.route('/chatbot', methods=['GET', 'POST'])
def chatbot_view():
    user_context = session.get('user_data', {})
    bot = VotingSystemChatbot(user_context)
    answer = ""
    if request.method == 'POST':
        question = request.form.get('question', '')
        answer = bot.answer(question)
    return render_template('chatbot.html', answer=answer)

