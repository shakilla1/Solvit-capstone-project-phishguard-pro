"""
Notifications Blueprint — /api/admin/notifications and /api/user/notifications
"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app import db
from app.models import Notification, AdminUser, TargetUser, NotificationCategory

notifications_bp = Blueprint("notifications", __name__)


# ── Admin notifications ─────────────────────────────────────
@notifications_bp.get("/api/admin/notifications")
@jwt_required()
def admin_list():
    claims   = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return jsonify({"error": "Admin access required"}), 403
    admin = AdminUser.query.filter_by(email=get_jwt_identity()).first_or_404()

    category = request.args.get("category")
    q = Notification.query.filter_by(admin_id=admin.id)
    if category:
        q = q.filter_by(category=category)
    notifs = q.order_by(Notification.created_at.desc()).limit(100).all()
    return jsonify([n.to_dict() for n in notifs]), 200


@notifications_bp.get("/api/admin/notifications/counts")
@jwt_required()
def admin_counts():
    claims = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return jsonify({"error": "Admin access required"}), 403
    admin = AdminUser.query.filter_by(email=get_jwt_identity()).first_or_404()

    unread = Notification.query.filter_by(admin_id=admin.id, read=False).count()
    campaign = Notification.query.filter_by(admin_id=admin.id, category=NotificationCategory.CAMPAIGN, read=False).count()
    return jsonify({"total": unread, "campaign": campaign}), 200


@notifications_bp.post("/api/admin/notifications/mark-all-read")
@jwt_required()
def admin_mark_all():
    claims = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return jsonify({"error": "Admin access required"}), 403
    admin = AdminUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    Notification.query.filter_by(admin_id=admin.id, read=False).update({"read": True})
    db.session.commit()
    return jsonify({"message": "All marked as read"}), 200


@notifications_bp.post("/api/admin/notifications/<int:notif_id>/read")
@jwt_required()
def admin_mark_one(notif_id):
    claims = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return jsonify({"error": "Admin access required"}), 403
    admin = AdminUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    n = Notification.query.filter_by(id=notif_id, admin_id=admin.id).first_or_404()
    n.read = True
    db.session.commit()
    return jsonify(n.to_dict()), 200


# ── User notifications ──────────────────────────────────────
@notifications_bp.get("/api/user/notifications")
@jwt_required()
def user_list():
    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    notifs = Notification.query.filter_by(target_user_id=user.id).order_by(Notification.created_at.desc()).limit(50).all()
    return jsonify([n.to_dict() for n in notifs]), 200


@notifications_bp.post("/api/user/notifications/mark-all-read")
@jwt_required()
def user_mark_all():
    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    Notification.query.filter_by(target_user_id=user.id, read=False).update({"read": True})
    db.session.commit()
    return jsonify({"message": "All marked as read"}), 200
