"""
Campaigns Blueprint — /api/admin/campaigns/*
Create, list, get, launch, pause, delete campaigns.
"""
import uuid
import logging
from datetime import datetime
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app import db
from app.models import (
    Campaign, CampaignTarget, CampaignStatus, TargetUser,
    AdminUser, EmailTemplate, SimulationEvent, EventType, Notification, NotificationCategory
)
from app.email_service import send_phishing_email, send_welcome_email

campaigns_bp = Blueprint("campaigns", __name__)
log = logging.getLogger(__name__)


def _require_admin():
    """Returns AdminUser or raises 403."""
    claims = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return None, (jsonify({"error": "Admin access required"}), 403)
    identity = get_jwt_identity()
    admin = AdminUser.query.filter_by(email=identity).first()
    if not admin:
        return None, (jsonify({"error": "Admin not found"}), 404)
    return admin, None


def _create_notification(admin_id, category, title, message, action_url=None):
    n = Notification(
        admin_id=admin_id, category=category,
        title=title, message=message, action_url=action_url
    )
    db.session.add(n)


# ── List campaigns ──────────────────────────────────────────
@campaigns_bp.get("/api/admin/campaigns")
@jwt_required()
def list_campaigns():
    admin, err = _require_admin()
    if err:
        return err
    campaigns = Campaign.query.filter_by(admin_id=admin.id).order_by(Campaign.created_at.desc()).all()
    return jsonify([c.to_dict() for c in campaigns]), 200


# ── Get single campaign ─────────────────────────────────────
@campaigns_bp.get("/api/admin/campaigns/<int:campaign_id>")
@jwt_required()
def get_campaign(campaign_id):
    admin, err = _require_admin()
    if err:
        return err
    c = Campaign.query.filter_by(id=campaign_id, admin_id=admin.id).first_or_404()
    return jsonify(c.to_dict(include_targets=True)), 200


# ── Get campaign targets ────────────────────────────────────
@campaigns_bp.get("/api/admin/campaigns/<int:campaign_id>/targets")
@jwt_required()
def get_targets(campaign_id):
    admin, err = _require_admin()
    if err:
        return err
    c = Campaign.query.filter_by(id=campaign_id, admin_id=admin.id).first_or_404()
    return jsonify([t.to_dict() for t in c.targets]), 200


# ── Create campaign ─────────────────────────────────────────
@campaigns_bp.post("/api/admin/campaigns")
@jwt_required()
def create_campaign():
    admin, err = _require_admin()
    if err:
        return err

    data        = request.get_json(silent=True) or {}
    name        = data.get("name", "").strip()
    description = data.get("description", "")
    difficulty  = data.get("difficulty", "MEDIUM").upper()
    template_id = data.get("templateId")
    auto_retest = data.get("autoRetest", False)
    retest_days = int(data.get("retestIntervalDays", 14))
    target_list = data.get("targets", [])

    if not name:
        return jsonify({"error": "Campaign name is required"}), 400
    if not template_id:
        return jsonify({"error": "Template ID is required"}), 400

    template = EmailTemplate.query.get(template_id)
    if not template:
        return jsonify({"error": "Email template not found"}), 404

    campaign = Campaign(
        name=name,
        description=description,
        difficulty=difficulty,
        status=CampaignStatus.DRAFT,
        admin_id=admin.id,
        template_id=template.id,
        auto_retest=auto_retest,
        retest_interval_days=retest_days if retest_days > 0 else 14,
    )
    db.session.add(campaign)
    db.session.flush()  # get campaign.id

    frontend_url = current_app.config["FRONTEND_URL"]
    targets_added = []
    for t in target_list:
        email = (t.get("email") or "").strip().lower()
        if not email:
            continue

        user = TargetUser.query.filter_by(email=email).first()
        if not user:
            import secrets
            from werkzeug.security import generate_password_hash as _hash_pw
            temp_pw = secrets.token_urlsafe(12)
            user = TargetUser(
                full_name=t.get("name", email),
                email=email,
                department=t.get("department", ""),
                password=_hash_pw(temp_pw, method="pbkdf2:sha256", salt_length=16),
                admin_id=admin.id,
                # Store the temp password in a retrievable form so we can
                # email it AFTER the victim clicks the phishing link.
                temp_password=temp_pw,
            )
            db.session.add(user)
            db.session.flush()
            log.info("New target user created silently for %s — credentials held until first click", email)

        ct = CampaignTarget(
            campaign_id=campaign.id,
            target_user_id=user.id,
            tracking_token=str(uuid.uuid4()),
        )
        db.session.add(ct)
        targets_added.append(ct)

    campaign.total_targets = len(targets_added)
    db.session.commit()

    return jsonify(campaign.to_dict()), 201



# ── Launch campaign ─────────────────────────────────────────
@campaigns_bp.post("/api/admin/campaigns/<int:campaign_id>/launch")
@jwt_required()
def launch_campaign(campaign_id):
    admin, err = _require_admin()
    if err:
        return err

    c = Campaign.query.filter_by(id=campaign_id, admin_id=admin.id).first_or_404()

    if not c.targets:
        return jsonify({"error": "No targets in this campaign"}), 400

    now     = datetime.utcnow()
    end_at  = now  # immediate mode — scheduler picks up within 60s

    for ct in c.targets:
        ct.scheduled_send_at = now
        db.session.add(ct)

    c.status            = CampaignStatus.ACTIVE
    c.launched_at       = now
    c.scheduled_start_at = now
    c.scheduled_end_at  = now
    if c.auto_retest:
        from datetime import timedelta
        c.next_retest_at = now + timedelta(days=c.retest_interval_days)

    db.session.commit()

    # Immediately send emails (don't wait for scheduler tick)
    sent = 0
    for ct in c.targets:
        try:
            ok = send_phishing_email(ct)
            if ok:
                ct.email_sent    = True
                ct.email_sent_at = datetime.utcnow()
                db.session.add(ct)
                c.emails_sent += 1
                sent += 1

                event = SimulationEvent(
                    campaign_id=c.id,
                    target_user_id=ct.target_user_id,
                    event_type=EventType.EMAIL_SENT,
                    tracking_token=ct.tracking_token,
                )
                db.session.add(event)
        except Exception as exc:
            log.error("Failed to send email to %s: %s", ct.target_user.email, exc)

    db.session.commit()

    _create_notification(
        admin.id, NotificationCategory.CAMPAIGN,
        "Campaign Launched",
        f'"{c.name}" is now active. {sent} email(s) sent.',
        f"/admin/campaigns/{c.id}"
    )
    db.session.commit()

    return jsonify({**c.to_dict(), "emailsSentNow": sent}), 200


# ── Toggle pause / resume ───────────────────────────────────
@campaigns_bp.post("/api/admin/campaigns/<int:campaign_id>/toggle-pause")
@jwt_required()
def toggle_pause(campaign_id):
    admin, err = _require_admin()
    if err:
        return err
    c = Campaign.query.filter_by(id=campaign_id, admin_id=admin.id).first_or_404()
    c.status = CampaignStatus.ACTIVE if c.status == CampaignStatus.PAUSED else CampaignStatus.PAUSED
    db.session.commit()
    return jsonify(c.to_dict()), 200


# ── Delete campaign ─────────────────────────────────────────
@campaigns_bp.delete("/api/admin/campaigns/<int:campaign_id>")
@jwt_required()
def delete_campaign(campaign_id):
    admin, err = _require_admin()
    if err:
        return err
    c = Campaign.query.filter_by(id=campaign_id, admin_id=admin.id).first_or_404()
    db.session.delete(c)
    db.session.commit()
    return jsonify({"message": "Campaign deleted"}), 200
