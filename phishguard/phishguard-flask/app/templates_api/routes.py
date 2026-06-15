"""
Templates Blueprint — /api/admin/templates and /api/templates/public
"""
import logging
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app import db
from app.models import EmailTemplate, AdminUser

templates_bp = Blueprint("templates", __name__)
log = logging.getLogger(__name__)


def _require_admin():
    claims = get_jwt()
    if claims.get("role") != "ROLE_ADMIN":
        return None, (jsonify({"error": "Admin access required"}), 403)
    admin = AdminUser.query.filter_by(email=get_jwt_identity()).first()
    return admin, None


# ── List all templates (admin) ──────────────────────────────
@templates_bp.get("/api/admin/templates")
@jwt_required()
def list_templates():
    admin, err = _require_admin()
    if err:
        return err
    # Return global defaults + admin's custom templates
    templates = EmailTemplate.query.filter(
        (EmailTemplate.is_default == True) | (EmailTemplate.admin_id == admin.id)
    ).all()
    return jsonify([t.to_dict() for t in templates]), 200


# ── Public templates (no auth — used by frontend sim pages) ─
@templates_bp.get("/api/templates/public")
def public_templates():
    templates = EmailTemplate.query.filter_by(is_default=True).all()
    # Strip html_body from public list for security
    result = []
    for t in templates:
        d = t.to_dict()
        d.pop("htmlBody", None)
        result.append(d)
    return jsonify(result), 200


# ── Create custom template ───────────────────────────────────
@templates_bp.post("/api/admin/templates")
@jwt_required()
def create_template():
    admin, err = _require_admin()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    required = ["name", "senderName", "senderEmail", "subject", "htmlBody"]
    missing  = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    t = EmailTemplate(
        name=data["name"],
        category=data.get("category", "Custom"),
        difficulty=data.get("difficulty", "MEDIUM"),
        sender_name=data["senderName"],
        sender_email=data["senderEmail"],
        subject=data["subject"],
        html_body=data["htmlBody"],
        landing_page_type=data.get("landingPageType", "generic"),
        is_default=False,
        admin_id=admin.id,
    )
    db.session.add(t)
    db.session.commit()
    return jsonify(t.to_dict()), 201


# ── Delete custom template ──────────────────────────────────
@templates_bp.delete("/api/admin/templates/<int:template_id>")
@jwt_required()
def delete_template(template_id):
    admin, err = _require_admin()
    if err:
        return err
    t = EmailTemplate.query.filter_by(id=template_id, admin_id=admin.id).first_or_404()
    db.session.delete(t)
    db.session.commit()
    return jsonify({"message": "Template deleted"}), 200
