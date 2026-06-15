"""
Email Service — sends phishing simulation emails and transactional emails.
When MAIL_ENABLED=false, logs to console (mock mode).
"""
import logging
from flask import current_app
from flask_mail import Message
from app import mail

log = logging.getLogger(__name__)


def _get_tracking_urls(token: str):
    base = current_app.config["APP_BASE_URL"].rstrip("/")
    frontend = current_app.config["FRONTEND_URL"].rstrip("/")
    return (
        f"{base}/api/open/{token}",          # 1×1 pixel open tracker (backend)
        f"{frontend}/track/{token}",          # click link (frontend route → backend via /api/track/)
    )


def send_phishing_email(campaign_target) -> bool:
    """
    Sends a phishing simulation email to a target.
    Returns True on success, False on failure.
    """
    ct       = campaign_target
    template = ct.campaign.template
    token    = ct.tracking_token
    name     = ct.target_user.full_name
    to_addr  = ct.target_user.email
    subject  = template.subject

    open_url, click_url = _get_tracking_urls(token)
    frontend = current_app.config["FRONTEND_URL"].rstrip("/")

    # Replace template placeholders
    body = (
        template.html_body
        .replace("{{NAME}}", name)
        .replace("{{TRACKING_URL}}", click_url)
        .replace("{{LANDING_URL}}", f"{frontend}/sim/{token}")
    )

    # Append invisible open-tracking pixel
    body += f'<img src="{open_url}" width="1" height="1" style="display:none" alt="" />'

    if not current_app.config["MAIL_ENABLED"]:
        log.info(
            "[MOCK EMAIL] To: %s | From: %s | Subject: %s | Click-token: %s",
            to_addr, template.sender_email, subject, token
        )
        return True

    try:
        msg = Message(
            subject=subject,
            sender=(template.sender_name, current_app.config["MAIL_DEFAULT_SENDER"]),
            recipients=[to_addr],
            html=body,
        )
        mail.send(msg)
        log.info("Phishing email sent to %s (campaign: %s)", to_addr, ct.campaign.name)
        return True
    except Exception as exc:
        log.error("Failed to send phishing email to %s: %s", to_addr, exc)
        return False


def send_transactional_email(to: str, subject: str, html_body: str) -> bool:
    """
    Generic transactional email (welcome, password reset, etc.)
    """
    if not current_app.config["MAIL_ENABLED"]:
        log.info("[MOCK EMAIL] To: %s | Subject: %s", to, subject)
        return True

    try:
        msg = Message(
            subject=subject,
            sender=("PhishGuard Pro", current_app.config["MAIL_DEFAULT_SENDER"]),
            recipients=[to],
            html=html_body,
        )
        mail.send(msg)
        log.info("Transactional email sent to %s", to)
        return True
    except Exception as exc:
        log.error("Transactional email to %s failed: %s", to, exc)
        return False


def send_welcome_email(to: str, full_name: str, temp_password: str, frontend_url: str):
    """Sends a welcome email to a newly created target user."""
    login_url = f"{frontend_url}/login"
    subject   = "Your PhishGuard Pro Training Account"
    html = f"""
<html><body style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;padding:20px">
<h2 style="color:#2563eb">Welcome to PhishGuard Pro, {_esc(full_name)}!</h2>
<p>You have been enrolled in a security awareness training programme. Below are your login credentials:</p>
<table style="border-collapse:collapse;width:100%;margin:16px 0">
  <tr>
    <td style="padding:8px;background:#f1f5f9;border:1px solid #cbd5e1"><strong>Email</strong></td>
    <td style="padding:8px;border:1px solid #cbd5e1">{_esc(to)}</td>
  </tr>
  <tr>
    <td style="padding:8px;background:#f1f5f9;border:1px solid #cbd5e1"><strong>Temporary Password</strong></td>
    <td style="padding:8px;border:1px solid #cbd5e1">{_esc(temp_password)}</td>
  </tr>
</table>
<p style="color:#dc2626"><strong>Please change your password immediately after logging in.</strong></p>
<p><a href="{login_url}" style="display:inline-block;padding:10px 20px;background:#2563eb;color:#fff;text-decoration:none;border-radius:6px">Log In Now</a></p>
<p style="color:#64748b;font-size:13px;margin-top:24px">If you did not expect this email, please contact your administrator.</p>
</body></html>"""
    send_transactional_email(to, subject, html)


def _esc(s: str) -> str:
    if not s:
        return ""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
