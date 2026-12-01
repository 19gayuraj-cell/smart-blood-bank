"""
email_module.py
------------------
Sends email notifications to donors when they are assigned to an
emergency blood request (Primary or Backup).

⚠️ SETUP REQUIRED before this will actually send emails:
   1. Use a Gmail account (or any SMTP provider).
   2. Gmail blocks normal passwords for apps -> generate an "App Password":
      Google Account -> Security -> 2-Step Verification -> App Passwords
   3. Fill in SENDER_EMAIL and SENDER_PASSWORD below.

If not configured, the app will NOT crash — it will just print a message
in the terminal instead of sending a real email (safe fallback for demo).
"""

import smtplib
from email.mime.text import MIMEText

# ---------------------------------------------------
# 🔧 CONFIGURE THESE (your email credentials)
# ---------------------------------------------------
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SENDER_EMAIL = "youremail@gmail.com"        # <-- change this
SENDER_PASSWORD = "your_16_char_app_password"  # <-- change this (App Password, not normal password)

EMAIL_CONFIGURED = (
    SENDER_EMAIL != "youremail@gmail.com" and
    SENDER_PASSWORD != "your_16_char_app_password"
)


def send_email(to_email: str, subject: str, body: str) -> bool:
    """Sends a plain-text email. Returns True if sent, False otherwise."""
    if not to_email:
        return False

    if not EMAIL_CONFIGURED:
        # Safe fallback for demo/testing without real SMTP credentials
        print(f"[EMAIL SIMULATED] To: {to_email} | Subject: {subject}\n{body}\n")
        return False

    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = SENDER_EMAIL
        msg["To"] = to_email

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, [to_email], msg.as_string())
        return True
    except Exception as e:
        print(f"[EMAIL ERROR] Could not send to {to_email}: {e}")
        return False


def notify_donor_assignment(donor_email: str, donor_name: str, blood_group: str,
                             hospital_name: str, urgency: str, role: str = "Primary") -> bool:
    """
    role = "Primary" or "Backup" — changes the email wording slightly.
    """
    if role == "Primary":
        subject = f"🩸 URGENT: {blood_group} Blood Needed - You're the Priority Donor"
        body = (
            f"Dear {donor_name},\n\n"
            f"An emergency request for {blood_group} blood has come in "
            f"at {hospital_name or 'the hospital'} (Urgency: {urgency}).\n\n"
            f"You have been selected as the PRIMARY donor based on your "
            f"availability and donation history.\n\n"
            f"Please respond to the hospital as soon as possible, or reply "
            f"if you are unable to donate at this time.\n\n"
            f"Thank you for saving lives.\n- Smart Blood Bank System"
        )
    else:
        subject = f"🩸 {blood_group} Blood Needed Soon - You're on Backup List"
        body = (
            f"Dear {donor_name},\n\n"
            f"There is an emergency request for {blood_group} blood at "
            f"{hospital_name or 'the hospital'}. You are currently on the "
            f"BACKUP donor list. You may be contacted shortly if needed.\n\n"
            f"Thank you for being ready to help.\n- Smart Blood Bank System"
        )

    return send_email(donor_email, subject, body)