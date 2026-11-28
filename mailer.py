import smtplib, ssl
from email.message import EmailMessage
import config

def configured():
    return bool(config.SMTP_USER and config.SMTP_PASSWORD)

def send(to, subject, text, html):
    """Returns True if sent, False if SMTP is not configured (message printed to the terminal instead)."""
    if not configured():
        print(f"\n===== EMAIL (SMTP not configured) =====\nTo: {to}\nSubject: {subject}\n{text}\n=======================================\n", flush=True)
        return False
    msg = EmailMessage()
    msg["Subject"], msg["To"] = subject, to
    msg["From"] = config.MAIL_FROM or config.SMTP_USER
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(config.SMTP_HOST, 465, context=ctx, timeout=15) as s:
            s.login(config.SMTP_USER, config.SMTP_PASSWORD); s.send_message(msg)
    else:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as s:
            s.starttls(context=ctx); s.login(config.SMTP_USER, config.SMTP_PASSWORD); s.send_message(msg)
    return True
