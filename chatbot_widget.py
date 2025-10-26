from PyQt5.QtWidgets import QWidget, QVBoxLayout, QTextEdit, QLineEdit, QPushButton
from chatbot import VotingSystemChatbot

class ChatbotWidget(QWidget):
    def __init__(self, user_context=None):
        super().__init__()
        self.setWindowTitle("Voting System Assistant")
        self.setMinimumSize(400, 300)
        self.chatbot = VotingSystemChatbot(user_context)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.input_field = QLineEdit()
        self.send_btn = QPushButton("Send")

        self.send_btn.clicked.connect(self.handle_send)
        self.input_field.returnPressed.connect(self.handle_send)

        layout.addWidget(self.chat_display)
        layout.addWidget(self.input_field)
        layout.addWidget(self.send_btn)

    def handle_send(self):
        question = self.input_field.text().strip()
        if question:
            self.chat_display.append(f"You: {question}")
            answer = self.chatbot.answer(question)
            self.chat_display.append(f"Bot: {answer}")
            self.input_field.clear()