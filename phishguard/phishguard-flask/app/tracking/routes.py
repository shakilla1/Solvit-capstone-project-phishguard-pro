"""
Tracking Blueprint — the heart of the phishing simulation.
Public endpoints (no auth required).

GET  /api/open/<token>       — 1x1 pixel email open tracker
GET  /api/track/<token>      — records link click, returns campaign info
POST /api/sim/<token>/submit — records credential submission
"""
import logging
from datetime import datetime
from flask import Blueprint, request, jsonify, current_app
from app import db
from app.models import (
    CampaignTarget, Campaign, SimulationEvent,
    EventType, Notification, NotificationCategory, TargetUser
)

tracking_bp = Blueprint("tracking", __name__)
log = logging.getLogger(__name__)

# 1×1 transparent GIF bytes
_PIXEL_GIF = bytes([
    71, 73, 70, 56, 57, 97, 1, 0, 1, 0, -128 & 0xFF, 0, 0,
    255, 255, 255, 0, 0, 0, 33, 249, 4, 0, 0, 0, 0, 0,
    44, 0, 0, 0, 0, 1, 0, 1, 0, 0, 2, 2, 68, 1, 0, 59
])


def _client_ip():
    forwarded = request.headers.get("X-Forwarded-For")
    return forwarded.split(",")[0].strip() if forwarded else request.remote_addr


def _add_notification(admin_id, category, title, message, action_url=None):
    n = Notification(
        admin_id=admin_id, category=category,
        title=title, message=message, action_url=action_url
    )
    db.session.add(n)


# ── Email Open Pixel ────────────────────────────────────────
@tracking_bp.get("/api/open/<token>")
def track_open(token):
    ct = CampaignTarget.query.filter_by(tracking_token=token).first()
    if ct and not ct.email_opened:
        ct.email_opened = True
        db.session.add(ct)
        c = ct.campaign
        c.emails_opened += 1
        db.session.add(c)

        db.session.add(SimulationEvent(
            campaign_id=c.id,
            target_user_id=ct.target_user_id,
            event_type=EventType.EMAIL_OPENED,
            tracking_token=token,
            ip_address=_client_ip(),
            user_agent=request.headers.get("User-Agent"),
        ))
        db.session.commit()

    from flask import Response
    return Response(_PIXEL_GIF, mimetype="image/gif",
                    headers={"Cache-Control": "no-store, no-cache, must-revalidate"})


# ── Link Click ──────────────────────────────────────────────
@tracking_bp.get("/api/track/<token>")
def track_click(token):
    ct = CampaignTarget.query.filter_by(tracking_token=token).first()
    if not ct:
        return jsonify({"error": "Invalid token"}), 404

    if not ct.link_clicked:
        ct.link_clicked = True
        ct.clicked_at   = datetime.utcnow()
        db.session.add(ct)

        c = ct.campaign
        c.links_clicked += 1
        db.session.add(c)

        db.session.add(SimulationEvent(
            campaign_id=c.id,
            target_user_id=ct.target_user_id,
            event_type=EventType.LINK_CLICKED,
            tracking_token=token,
            ip_address=_client_ip(),
            user_agent=request.headers.get("User-Agent"),
        ))

        # Increase risk score
        user = ct.target_user
        user.risk_score = min(100, user.risk_score + 20)
        db.session.add(user)

        # ── Send credentials NOW (first time victim clicks the phishing link) ──
        # New users only receive their login details AFTER being caught, not before.
        if user.temp_password:
            try:
                from app.email_service import send_welcome_email
                frontend_url = current_app.config["FRONTEND_URL"]
                send_welcome_email(user.email, user.full_name, user.temp_password, frontend_url)
                log.info("Credentials email sent to %s after first phishing click", user.email)
                # Clear the temp password — it's been delivered
                user.temp_password = None
                db.session.add(user)
            except Exception as exc:
                log.warning("Could not send credentials email to %s: %s", user.email, exc)

        _add_notification(
            c.admin_id, NotificationCategory.CAMPAIGN,
            "Link Clicked 🎣",
            f'{user.full_name} clicked a phishing link in "{c.name}"',
            f"/admin/campaigns/{c.id}"
        )
        db.session.commit()

    return jsonify({
        "campaignName": ct.campaign.name,
        "landingType":  ct.campaign.template.landing_page_type if ct.campaign.template else "generic",
        "token":        token,
    }), 200



# ── Credential Submission ───────────────────────────────────
@tracking_bp.post("/api/sim/<token>/submit")
def submit_credentials(token):
    ct = CampaignTarget.query.filter_by(tracking_token=token).first()
    if not ct:
        return jsonify({"error": "Invalid token"}), 404

    data        = request.get_json(silent=True) or {}
    username    = data.get("username", "")
    raw_pw      = data.get("password", "")
    landing_type = data.get("landingType", "generic")

    ct.credentials_submitted = True
    ct.submitted_at          = datetime.utcnow()
    db.session.add(ct)

    c = ct.campaign
    c.credentials_submitted += 1
    db.session.add(c)

    # Mask password: first char + stars
    masked = (raw_pw[0] + "*" * (len(raw_pw) - 1)) if raw_pw else "****"

    from werkzeug.security import generate_password_hash as _hash_pw
    pw_hash = _hash_pw(raw_pw, method="pbkdf2:sha256", salt_length=8) if raw_pw else ""

    db.session.add(SimulationEvent(
        campaign_id=c.id,
        target_user_id=ct.target_user_id,
        event_type=EventType.CREDENTIALS_SUBMITTED,
        tracking_token=token,
        ip_address=_client_ip(),
        user_agent=request.headers.get("User-Agent"),
        captured_username=username,
        captured_password_hash=pw_hash,
        captured_password_masked=masked,
        landing_page_type=landing_type,
    ))

    # Increase risk score
    user = ct.target_user
    user.risk_score = min(100, user.risk_score + 35)
    db.session.add(user)

    _add_notification(
        c.admin_id, NotificationCategory.CAMPAIGN,
        "Credentials Submitted ⚠️",
        f'{user.full_name} submitted credentials on a fake {landing_type} page in "{c.name}"',
        f"/admin/campaigns/{c.id}"
    )
    db.session.commit()

    return jsonify({
        "username":       username,
        "passwordMasked": masked,
        "landingType":    landing_type,
        "capturedAt":     datetime.utcnow().isoformat(),
        "ipAddress":      _client_ip(),
    }), 200
