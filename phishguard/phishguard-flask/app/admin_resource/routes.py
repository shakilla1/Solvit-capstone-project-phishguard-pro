"""
Admin Resource Blueprint — /api/admin/*
Target user management, analytics, education progress, event logs, reports.
"""
import logging
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app import db
from app.models import (
    AdminUser, TargetUser, Campaign, CampaignTarget,
    SimulationEvent, TrainingProgress, EventType
)

admin_resource_bp = Blueprint("admin_resource", __name__)
log = logging.getLogger(__name__)


def _require_admin():
    claims = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return None, (jsonify({"error": "Admin access required"}), 403)
    admin = AdminUser.query.filter_by(email=get_jwt_identity()).first()
    return admin, None


# ── Admin Profile ────────────────────────────────────────────
@admin_resource_bp.get("/api/admin/profile")
@jwt_required()
def get_profile():
    admin, err = _require_admin()
    if err:
        return err
    return jsonify(admin.to_dict()), 200


@admin_resource_bp.put("/api/admin/profile")
@jwt_required()
def update_profile():
    admin, err = _require_admin()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    if "fullName" in data:
        admin.full_name = data["fullName"]
    if "organisationName" in data:
        admin.organisation_name = data["organisationName"]
    db.session.commit()
    return jsonify(admin.to_dict()), 200


# ── Target Users ─────────────────────────────────────────────
@admin_resource_bp.get("/api/admin/users")
@jwt_required()
def list_users():
    admin, err = _require_admin()
    if err:
        return err
    users = TargetUser.query.filter_by(admin_id=admin.id).all()
    result = []
    for u in users:
        d = u.to_dict()
        d["clicks"]      = CampaignTarget.query.filter_by(target_user_id=u.id, link_clicked=True).count()
        d["submissions"] = CampaignTarget.query.filter_by(target_user_id=u.id, credentials_submitted=True).count()
        d["campaigns"]   = CampaignTarget.query.filter_by(target_user_id=u.id).count()
        from app.models import TrainingProgress
        d["trainings"]   = TrainingProgress.query.filter_by(target_user_id=u.id).count()
        result.append(d)
    return jsonify(result), 200


@admin_resource_bp.post("/api/admin/users")
@jwt_required()
def create_user():
    admin, err = _require_admin()
    if err:
        return err
    data      = request.get_json(silent=True) or {}
    full_name = data.get("fullName", "").strip()
    email     = data.get("email", "").strip().lower()
    dept      = data.get("department", "")

    if not full_name or not email:
        return jsonify({"error": "fullName and email are required"}), 400
    if TargetUser.query.filter_by(email=email).first():
        return jsonify({"error": "Email already exists"}), 409

    import secrets
    from werkzeug.security import generate_password_hash as _hash_pw
    temp_pw = secrets.token_urlsafe(12)
    user = TargetUser(
        full_name=full_name, email=email, department=dept,
        password=_hash_pw(temp_pw, method="pbkdf2:sha256", salt_length=16),
        admin_id=admin.id,
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({**user.to_dict(), "tempPassword": temp_pw}), 201


@admin_resource_bp.delete("/api/admin/users/<int:user_id>")
@jwt_required()
def delete_user(user_id):
    admin, err = _require_admin()
    if err:
        return err
    user = TargetUser.query.filter_by(id=user_id, admin_id=admin.id).first_or_404()
    db.session.delete(user)
    db.session.commit()
    return jsonify({"message": "User deleted"}), 200


# ── Dashboard Stats (what Analytics.vue + Dashboard.vue actually call) ──────
@admin_resource_bp.get("/api/admin/dashboard/stats")
@jwt_required()
def dashboard_stats():
    admin, err = _require_admin()
    if err:
        return err

    campaigns     = Campaign.query.filter_by(admin_id=admin.id).all()
    emails_sent   = sum(c.emails_sent           for c in campaigns)
    links_clicked = sum(c.links_clicked         for c in campaigns)
    creds_sub     = sum(c.credentials_submitted for c in campaigns)
    trained       = sum(c.trainings_completed   for c in campaigns)

    click_rate      = round((links_clicked / emails_sent * 100) if emails_sent else 0, 1)
    submission_rate = round((creds_sub     / emails_sent * 100) if emails_sent else 0, 1)

    # Per-campaign trend (for charts)
    trend = []
    for c in sorted(campaigns, key=lambda x: x.created_at):
        cr = round((c.links_clicked / c.emails_sent * 100) if c.emails_sent else 0, 1)
        sr = round((c.credentials_submitted / c.emails_sent * 100) if c.emails_sent else 0, 1)
        trend.append({
            "name":           c.name,
            "clickRate":      cr,
            "submissionRate": sr,
            "emailsSent":     c.emails_sent,
        })

    # Campaign status counts
    status_counts = {}
    for c in campaigns:
        status_counts[c.status] = status_counts.get(c.status, 0) + 1

    # Recent activity (last 10 events across all campaigns)
    campaign_ids = [c.id for c in campaigns]
    recent_events = []
    if campaign_ids:
        recent_events = (
            SimulationEvent.query
            .filter(SimulationEvent.campaign_id.in_(campaign_ids))
            .order_by(SimulationEvent.occurred_at.desc())
            .limit(10)
            .all()
        )

    recent_activity = []
    for e in recent_events:
        user_name = e.target_user.full_name if e.target_user else "Unknown"
        recent_activity.append({
            "user":        user_name,
            "eventType":   str(e.event_type),
            "occurredAt":  e.occurred_at.isoformat() if e.occurred_at else None,
            "campaignId":  e.campaign_id,
        })

    # Top at-risk users (highest risk score)
    at_risk_users = (
        TargetUser.query
        .filter_by(admin_id=admin.id)
        .filter(TargetUser.risk_score > 0)
        .order_by(TargetUser.risk_score.desc())
        .limit(5)
        .all()
    )

    return jsonify({
        # Stat cards
        "totalCampaigns":       len(campaigns),
        "emailsSent":           emails_sent,
        "clickRate":            click_rate,
        "submissionRate":       submission_rate,
        "linksClicked":         links_clicked,
        "credentialsSubmitted": creds_sub,
        "trainingsCompleted":   trained,
        # Chart data
        "trend":                trend,
        "statusCounts":         status_counts,
        # Sidebar widgets
        "recentActivity":       recent_activity,
        "atRiskUsers": [{
            "id":         u.id,
            "fullName":   u.full_name,
            "email":      u.email,
            "department": u.department,
            "riskScore":  u.risk_score,
        } for u in at_risk_users],
    }), 200


# ── Old analytics endpoint — kept for compatibility ───────────
@admin_resource_bp.get("/api/admin/analytics")
@jwt_required()
def get_analytics():
    """Alias to dashboard/stats for backwards compatibility."""
    return dashboard_stats()


# ── Education Monitor ─────────────────────────────────────────
@admin_resource_bp.get("/api/admin/education/progress")
@jwt_required()
def education_progress():
    """
    Returns flat list of TrainingProgress rows enriched with targetUser info.
    EducationMonitor.vue iterates `sessions` and reads:
      row.targetUser.fullName, row.targetUser.email,
      row.topicTitle, row.status, row.score, row.attempts, row.completedAt, row.topicId
    """
    admin, err = _require_admin()
    if err:
        return err

    users = TargetUser.query.filter_by(admin_id=admin.id).all()
    sessions = []
    for u in users:
        for p in u.training_progress:
            sessions.append({
                "id":          p.id,
                "topicId":     p.topic_id,
                "topicTitle":  p.topic_title,
                "status":      p.status,
                "score":       p.score,
                "attempts":    p.attempts,
                "completedAt": p.completed_at.isoformat() if p.completed_at else None,
                "targetUser": {
                    "id":       u.id,
                    "fullName": u.full_name,
                    "email":    u.email,
                    "department": u.department,
                },
            })

    return jsonify(sessions), 200


# ── Event Logs ────────────────────────────────────────────────
@admin_resource_bp.get("/api/admin/events")
@jwt_required()
def event_logs():
    """
    Returns event log rows matching the shape EventLogs.vue expects:
      event.timestamp, event.user, event.campaign, event.event, event.ip, event.device
    """
    admin, err = _require_admin()
    if err:
        return err

    campaign_ids = [c.id for c in Campaign.query.filter_by(admin_id=admin.id).all()]
    if not campaign_ids:
        return jsonify([]), 200

    events = (
        SimulationEvent.query
        .filter(SimulationEvent.campaign_id.in_(campaign_ids))
        .order_by(SimulationEvent.occurred_at.desc())
        .limit(200)
        .all()
    )

    # Map EventType to friendly display label
    label_map = {
        "LINK_CLICKED":            "Clicked",
        "CREDENTIALS_SUBMITTED":   "Submitted",
        "EMAIL_OPENED":            "Opened",
        "TRAINING_STARTED":        "Training Started",
        "TRAINING_COMPLETED":      "Training Completed",
    }

    def _parse_device(ua):
        """Convert a raw User-Agent string into a concise 'Browser · OS' label."""
        if not ua or ua == 'unavailable':
            return "Not recorded"
        ua_lower = ua.lower()
        # Browser detection (order matters — most specific first)
        if "edg/" in ua_lower or "edge/" in ua_lower:
            browser = "Edge"
        elif "opr/" in ua_lower or "opera" in ua_lower:
            browser = "Opera"
        elif "firefox/" in ua_lower:
            browser = "Firefox"
        elif "chrome/" in ua_lower:
            browser = "Chrome"
        elif "safari/" in ua_lower:
            browser = "Safari"
        elif "msie" in ua_lower or "trident/" in ua_lower:
            browser = "IE"
        elif "curl" in ua_lower:
            browser = "cURL"
        elif "python" in ua_lower:
            browser = "Python"
        elif "powershell" in ua_lower:
            browser = "PowerShell"
        elif "postman" in ua_lower:
            browser = "Postman"
        else:
            browser = "Browser"
        # OS detection
        if "android" in ua_lower:
            os_name = "Android"
        elif "iphone" in ua_lower or "ipad" in ua_lower:
            os_name = "iOS"
        elif "windows nt" in ua_lower:
            os_name = "Windows"
        elif "mac os x" in ua_lower or "macintosh" in ua_lower:
            os_name = "macOS"
        elif "linux" in ua_lower:
            os_name = "Linux"
        else:
            os_name = "Unknown OS"
        return f"{browser} · {os_name}"

    def _display_ip(ip):
        if not ip or ip == 'unavailable':
            return "Not recorded"
        # Docker bridge IP — show with note
        if ip in ("172.18.0.1", "172.17.0.1", "127.0.0.1", "::1"):
            return f"{ip} (LAN)"
        return ip

    result = []
    for e in events:
        raw_type = str(e.event_type)
        result.append({
            "timestamp": e.occurred_at.strftime("%Y-%m-%d %H:%M:%S") if e.occurred_at else "—",
            "user":      e.target_user.full_name if e.target_user else "Unknown",
            "campaign":  e.campaign.name if e.campaign else "—",
            "event":     label_map.get(raw_type, raw_type.replace("_", " ").title()),
            "ip":        _display_ip(e.ip_address),
            "device":    _parse_device(e.user_agent),
            # raw type for colour coding
            "eventType": raw_type,
        })

    return jsonify(result), 200



# ── Admin Leaderboard ─────────────────────────────────────────
@admin_resource_bp.get("/api/admin/leaderboard")
@jwt_required()
def admin_leaderboard():
    """
    Returns leaderboard rows shaped for AdminLeaderboard.vue:
      user.rank, user.name, user.avatar, user.dept, user.points,
      user.campaigns, user.avgScore, user.badge, user.change
    """
    admin, err = _require_admin()
    if err:
        return err

    users = (
        TargetUser.query
        .filter_by(admin_id=admin.id)
        .order_by(TargetUser.total_points.desc())
        .all()
    )

    result = []
    for i, u in enumerate(users, start=1):
        # Average quiz score across completed topics
        completed = [p for p in u.training_progress if p.score is not None]
        avg_score = round(sum(p.score for p in completed) / len(completed)) if completed else 0

        # Number of campaigns this user was targeted in
        campaigns_count = CampaignTarget.query.filter_by(target_user_id=u.id).count()

        # Initials for avatar
        parts  = u.full_name.split()
        avatar = (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else u.full_name[:2].upper()

        result.append({
            "rank":      i,
            "name":      u.full_name,
            "avatar":    avatar,
            "dept":      u.department or "—",
            "points":    u.total_points,
            "campaigns": campaigns_count,
            "avgScore":  avg_score,
            "badge":     u.current_badge or "Newcomer",
            "riskScore": u.risk_score,
            "change":    0,  # trend vs previous period (future feature)
        })

    return jsonify(result), 200


# ── Reports ───────────────────────────────────────────────────
@admin_resource_bp.get("/api/admin/reports")
@jwt_required()
def reports():
    admin, err = _require_admin()
    if err:
        return err

    campaigns = Campaign.query.filter_by(admin_id=admin.id).all()
    report = []
    for c in campaigns:
        cr = round((c.links_clicked / c.emails_sent * 100) if c.emails_sent else 0, 1)
        sr = round((c.credentials_submitted / c.emails_sent * 100) if c.emails_sent else 0, 1)
        tcr = round((c.trainings_completed / c.links_clicked * 100) if c.links_clicked else 0, 1)
        report.append({
            "id":       c.id,
            "name":     f"{c.name} — Full Report",
            "campaign": c.name,
            "date":     c.created_at.strftime("%b %d, %Y") if c.created_at else "—",
            "type":     "PDF",
            "stats": {
                "emailsSent":             c.emails_sent,
                "linksClicked":           c.links_clicked,
                "credentialsSubmitted":   c.credentials_submitted,
                "trainingsCompleted":     c.trainings_completed,
                "clickRate":              cr,
                "credentialRate":         sr,
                "trainingCompletionRate": tcr,
            },
        })
    return jsonify(report), 200
