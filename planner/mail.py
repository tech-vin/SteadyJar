import smtplib
from email.message import EmailMessage

from flask import current_app


def send_email(subject, recipient, body):
    """Send a plain-text email.

    If MAIL_SERVER is not configured, the email is printed to the console
    instead — handy for local development without a real mail provider.
    """
    server = current_app.config.get("MAIL_SERVER")

    if not server:
        print(f"--- Email to {recipient} ---\nSubject: {subject}\n\n{body}\n--- end email ---")
        return

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = current_app.config.get("MAIL_DEFAULT_SENDER")
    message["To"] = recipient
    message.set_content(body)

    port = current_app.config.get("MAIL_PORT", 587)
    username = current_app.config.get("MAIL_USERNAME")
    password = current_app.config.get("MAIL_PASSWORD")

    with smtplib.SMTP(server, port) as smtp:
        if current_app.config.get("MAIL_USE_TLS", True):
            smtp.starttls()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(message)
