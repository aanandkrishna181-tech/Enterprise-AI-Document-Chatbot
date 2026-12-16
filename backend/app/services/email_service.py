
import os
import smtplib

from email.message import EmailMessage


def send_password_reset_email(
    recipient_email: str,
    reset_link: str
):
    """
    Send a password-reset email using Gmail SMTP.
    """

    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))

    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender_email = os.getenv("SMTP_FROM_EMAIL")

    if not all([
        smtp_username,
        smtp_password,
        sender_email
    ]):
        raise RuntimeError(
            "Gmail SMTP configuration is incomplete."
        )

    message = EmailMessage()

    message["Subject"] = "Reset your Nexora AI password"
    message["From"] = sender_email
    message["To"] = recipient_email

    message.set_content(
        f"""
Hello,

We received a request to reset your Nexora AI password.

Click the link below to create a new password:

{reset_link}

This link expires in 20 minutes and can only be used once.

If you did not request a password reset, you can safely
ignore this email.

Regards,
Nexora AI Team
Your Intelligent AI Workspace
"""
    )

    try:
        with smtplib.SMTP(
            smtp_host,
            smtp_port,
            timeout=20
        ) as server:

            server.starttls()

            server.login(
                smtp_username,
                smtp_password
            )

            server.send_message(message)

    except Exception as error:
        # Do not log passwords or reset tokens.
        raise RuntimeError(
            "Unable to send password-reset email."
        ) from error
