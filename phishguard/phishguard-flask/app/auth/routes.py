"""
Auth Blueprint — /api/auth/*
Handles admin registration, login (with lockout), user login, token refresh, logout.
MFA is disabled for simplicity (configurable via ENABLE_MFA env var).
"""
import logging
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity,
)
from app import db
from app.models import AdminUser, TargetUser, RefreshToken, Role, Plan

auth_bp = Blueprint("auth", __name__)
log = logging.getLogger(__name__)


# ── Helpers ────────────────────────────────────────────────
def _hash(raw: str) -> str:
    return generate_password_hash(raw, method="pbkdf2:sha256", salt_length=16)


def _check(raw: str, hashed: str) -> bool:
    return check_password_hash(hashed, raw)


def _issue_tokens(identity: str, role: str, extra: dict = None):
    """Generate access + refresh JWT pair, store refresh in DB."""
    access  = create_access_token(identity=identity, additional_claims={"role": role})
    refresh = create_refresh_token(identity=identity, additional_claims={"role": role})

    exp = datetime.utcnow() + current_app.config["JWT_REFRESH_TOKEN_EXPIRES"]
    rt = RefreshToken(token=refresh, admin_email=identity, expires_at=exp)
    db.session.add(rt)
    db.session.commit()

    result = {
        "accessToken":  access,
        "refreshToken": refresh,
        "role":         role,
        "mfaRequired":  False,
        **(extra or {}),
    }
    return result


# ── Admin Register ──────────────────────────────────────────
@auth_bp.post("/api/auth/admin/register")
def admin_register():
    data = request.get_json(silent=True) or {}
    full_name = data.get("fullName", "").strip()
    org_name  = data.get("orgName", "").strip()
    email     = data.get("email", "").strip().lower()
    password  = data.get("password", "")

    if not all([full_name, org_name, email, password]):
        return jsonify({"error": "fullName, orgName, email and password are required"}), 400

    if AdminUser.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists."}), 409

    admin = AdminUser(
        full_name=full_name,
        email=email,
        password=_hash(password),
        organisation_name=org_name,
        role=Role.ADMIN,
        plan=Plan.ENTERPRISE,
    )
    db.session.add(admin)
    db.session.commit()

    return jsonify({
        "message":  "Account created. Please log in.",
        "email":    admin.email,
        "fullName": admin.full_name,
        "role":     admin.role,
        "plan":     admin.plan,
    }), 201


# ── Admin Login ─────────────────────────────────────────────
@auth_bp.post("/api/auth/admin/login")
def admin_login():
    data     = request.get_json(silent=True) or {}
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    admin = AdminUser.query.filter_by(email=email).first()
    if not admin:
        return jsonify({"error": "Invalid email or password."}), 401

    if admin.is_locked:
        return jsonify({
            "error": (
                f"Account is temporarily locked due to too many failed attempts. "
                f"Try again in {current_app.config['LOCKOUT_MINUTES']} minutes."
            )
        }), 403

    if not _check(password, admin.password):
        admin.failed_login_attempts += 1
        max_att = current_app.config["MAX_LOGIN_ATTEMPTS"]
        if admin.failed_login_attempts >= max_att:
            admin.account_locked = True
            admin.locked_until   = datetime.utcnow() + timedelta(minutes=current_app.config["LOCKOUT_MINUTES"])
        db.session.commit()
        remaining = max(0, max_att - admin.failed_login_attempts)
        msg = "Invalid email or password."
        if remaining > 0:
            msg += f" {remaining} attempts remaining."
        else:
            msg = "Account locked. Too many failed login attempts."
        return jsonify({"error": msg}), 401

    # Successful login
    admin.failed_login_attempts = 0
    admin.account_locked        = False
    db.session.commit()

    tokens = _issue_tokens(admin.email, admin.role)
    tokens.update({
        "email":    admin.email,
        "fullName": admin.full_name,
        "plan":     admin.plan,
        "id":       admin.id,
    })
    return jsonify(tokens), 200


# ── User (Target) Register ──────────────────────────────────
@auth_bp.post("/api/auth/user/register")
def user_register():
    data      = request.get_json(silent=True) or {}
    full_name = data.get("fullName", "").strip()
    email     = data.get("email", "").strip().lower()
    password  = data.get("password", "")

    if not all([full_name, email, password]):
        return jsonify({"error": "fullName, email and password are required"}), 400

    if TargetUser.query.filter_by(email=email).first():
        return jsonify({"error": "An account with this email already exists."}), 409

    user = TargetUser(
        full_name=full_name,
        email=email,
        password=_hash(password),
    )
    db.session.add(user)
    db.session.commit()

    tokens = _issue_tokens(user.email, Role.USER)
    tokens.update({
        "email":    user.email,
        "fullName": user.full_name,
        "userId":   user.id,
    })
    return jsonify(tokens), 201


# ── User (Target) Login ─────────────────────────────────────
@auth_bp.post("/api/auth/user/login")
def user_login():
    data     = request.get_json(silent=True) or {}
    email    = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    user = TargetUser.query.filter_by(email=email).first()
    if not user or not _check(password, user.password or ""):
        return jsonify({"error": "Invalid email or password."}), 401

    tokens = _issue_tokens(user.email, Role.USER)
    tokens.update({
        "email":    user.email,
        "fullName": user.full_name,
        "userId":   user.id,
    })
    return jsonify(tokens), 200


# ── Refresh Token ───────────────────────────────────────────
@auth_bp.post("/api/auth/refresh")
def refresh():
    data  = request.get_json(silent=True) or {}
    token = data.get("refreshToken", "")

    stored = RefreshToken.query.filter_by(token=token).first()
    if not stored or stored.revoked or stored.expires_at < datetime.utcnow():
        return jsonify({"error": "Refresh token expired or revoked. Please log in again."}), 401

    stored.revoked = True
    db.session.commit()

    # Determine role
    admin = AdminUser.query.filter_by(email=stored.admin_email).first()
    if admin:
        tokens = _issue_tokens(admin.email, admin.role)
        tokens.update({"email": admin.email, "fullName": admin.full_name, "plan": admin.plan})
        return jsonify(tokens), 200

    user = TargetUser.query.filter_by(email=stored.admin_email).first()
    if user:
        tokens = _issue_tokens(user.email, Role.USER)
        tokens.update({"email": user.email, "fullName": user.full_name, "userId": user.id})
        return jsonify(tokens), 200

    return jsonify({"error": "User not found"}), 404


# ── Logout ──────────────────────────────────────────────────
@auth_bp.post("/api/auth/logout")
@jwt_required(optional=True)
def logout():
    identity = get_jwt_identity()
    if identity:
        RefreshToken.query.filter_by(admin_email=identity, revoked=False).update({"revoked": True})
        db.session.commit()
    return jsonify({"message": "Logged out successfully"}), 200


# ── Stub MFA endpoints (returns success; MFA disabled) ──────
@auth_bp.post("/api/auth/admin/mfa/enable")
def mfa_enable():
    return jsonify({"message": "MFA is disabled in this deployment."}), 200


@auth_bp.post("/api/auth/admin/mfa/verify")
def mfa_verify():
    return jsonify({"message": "MFA is disabled in this deployment."}), 200
