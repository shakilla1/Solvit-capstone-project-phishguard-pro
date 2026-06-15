"""
Training Blueprint — /api/user/training/*
Handles quiz progress tracking for the learning platform.
"""
import json
import logging
from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app import db
from app.models import (
    TargetUser, TrainingProgress, CampaignTarget,
    SimulationEvent, EventType, Notification, NotificationCategory
)

training_bp = Blueprint("training", __name__)
log = logging.getLogger(__name__)


def _client_ip():
    """Return the real client IP, respecting X-Forwarded-For if set by a proxy."""
    forwarded = request.headers.get("X-Forwarded-For")
    return forwarded.split(",")[0].strip() if forwarded else request.remote_addr


# ── Static training topics ──────────────────────────────────
# ── Topic definitions — IDs must match the frontend allTopics keys exactly ──
TOPICS = [
    {
        "id": "email-red-flags",
        "title": "Spotting Email Red Flags",
        "description": "Learn to identify phishing emails by their warning signs.",
        "duration": "4 min read",
        "points": 100,
        "questions": [
            {"id": 0, "text": "Which email address is most likely from a phisher?",
             "options": ["support@paypal.com", "support@paypa1-secure.com", "noreply@paypal.com", "help@paypal.com"],
             "correct": 1},
            {"id": 1, "text": "A phishing email typically tries to create a sense of:",
             "options": ["Excitement", "Urgency or fear", "Curiosity about discounts", "Trust through long explanations"],
             "correct": 1},
            {"id": 2, "text": "You receive an unexpected invoice PDF from 'accounts@company-hr.net'. What should you do?",
             "options": ["Open it immediately", "Forward it to colleagues", "Contact the real sender via a known number to verify", "Reply asking if it is legitimate"],
             "correct": 2},
            {"id": 3, "text": "Which of these is NOT a typical red flag in phishing emails?",
             "options": ["Generic greeting like 'Dear Customer'", "Request to click a link urgently", "Email from your manager's exact company address", "Threat of account suspension"],
             "correct": 2},
        ]
    },
    {
        "id": "suspicious-links",
        "title": "Identifying Suspicious Links",
        "description": "Understand URL tricks, lookalike domains, and link inspection.",
        "duration": "4 min read",
        "points": 100,
        "questions": [
            {"id": 0, "text": "Before clicking a link in an email, what should you do?",
             "options": ["Click it to see where it goes", "Hover over it to preview the actual URL", "Copy and paste it anywhere", "Ask a colleague to click it first"],
             "correct": 1},
            {"id": 1, "text": "A link shows 'https://microsoft.com.login-verify.net/signin'. Is it safe?",
             "options": ["Yes — it contains 'microsoft.com'", "No — the real domain is 'login-verify.net', not 'microsoft.com'", "Yes — it uses HTTPS", "Cannot tell without clicking"],
             "correct": 1},
            {"id": 2, "text": "Does HTTPS mean a website is safe?",
             "options": ["Yes — HTTPS always means it is legitimate", "No — HTTPS only encrypts traffic, not the legitimacy of the site", "Only if it has a padlock icon", "Yes, phishers cannot use HTTPS"],
             "correct": 1},
            {"id": 3, "text": "Which is a URL obfuscation technique used by attackers?",
             "options": ["Using a well-known domain", "Replacing letters with numbers (e.g. paypa1.com)", "Adding 'www' to the URL", "Using a short URL from a trusted service"],
             "correct": 1},
        ]
    },
    {
        "id": "domain-spoofing",
        "title": "Domain Spoofing & Lookalikes",
        "description": "Recognise fake domains designed to impersonate trusted brands.",
        "duration": "4 min read",
        "points": 100,
        "questions": [
            {"id": 0, "text": "Which domain is a spoofed version of 'amazon.com'?",
             "options": ["amazon.co.uk", "arnazon.com", "shop.amazon.com", "amazon-support.com"],
             "correct": 1},
            {"id": 1, "text": "What is a homograph attack?",
             "options": ["Sending multiple phishing emails", "Using visually similar characters from other alphabets in a domain name", "Spoofing the email sender name", "Creating a fake login page"],
             "correct": 1},
            {"id": 2, "text": "An email arrives from 'security@g00gle.com'. What is suspicious?",
             "options": ["The word 'security'", "The zeros instead of 'o' in the domain", "The use of email", "Nothing — it looks fine"],
             "correct": 1},
            {"id": 3, "text": "How can you verify a domain is legitimate before entering credentials?",
             "options": ["Check if the email looks professional", "Manually type the known URL directly into your browser", "Look at the email subject line", "Check if the site has a logo"],
             "correct": 1},
        ]
    },
    {
        "id": "social-engineering",
        "title": "Social Engineering Tactics",
        "description": "Recognise manipulation techniques used by attackers.",
        "duration": "5 min read",
        "points": 100,
        "questions": [
            {"id": 0, "text": "What is social engineering?",
             "options": ["Hacking into computer systems", "Manipulating people psychologically to give up information", "Writing malicious code", "Sending bulk emails"],
             "correct": 1},
            {"id": 1, "text": "Someone calls claiming to be IT support and asks for your password to fix an issue. What do you do?",
             "options": ["Give it — they are IT", "Refuse — no legitimate IT staff need your password", "Give only your username", "Ask them to email you instead"],
             "correct": 1},
            {"id": 2, "text": "What makes spear phishing more dangerous than regular phishing?",
             "options": ["It uses more emails", "It is personalised and targeted using researched information about the victim", "It only targets executives", "It uses phone calls"],
             "correct": 1},
            {"id": 3, "text": "Which psychological trigger is used in: 'Only 2 hours left before your account is locked'?",
             "options": ["Authority", "Reciprocity", "Urgency and fear", "Social proof"],
             "correct": 2},
        ]
    },
    {
        "id": "credential-safety",
        "title": "Protecting Your Credentials",
        "description": "Best practices for passwords, MFA, and what to do if phished.",
        "duration": "4 min read",
        "points": 100,
        "questions": [
            {"id": 0, "text": "What is credential stuffing?",
             "options": ["Creating very long passwords", "Using stolen username/password pairs from one breach to access other sites", "Encrypting your credentials", "Storing passwords in a browser"],
             "correct": 1},
            {"id": 1, "text": "Which is the strongest form of MFA?",
             "options": ["SMS one-time code", "Security question", "Authenticator app or hardware key", "Email OTP"],
             "correct": 2},
            {"id": 2, "text": "You realise you just submitted your work email password on a fake site. What is your FIRST action?",
             "options": ["Wait to see if anything happens", "Immediately change your password on the real site", "Delete the phishing email", "Tell a colleague"],
             "correct": 1},
            {"id": 3, "text": "Why is reusing the same password across multiple sites dangerous?",
             "options": ["It is not dangerous", "One breach exposes all your accounts using that password", "It slows down hackers", "Password managers do not support it"],
             "correct": 1},
        ]
    },
    {
        "id": "final-assessment",
        "title": "Final Security Assessment",
        "description": "Test your overall security awareness across all topics.",
        "duration": "6 min read",
        "points": 150,
        "questions": [
            {"id": 0, "text": "An email claims your bank account is suspended and asks you to click a link to verify. What do you do?",
             "options": ["Click the link — your bank is contacting you", "Call your bank's official number to verify before doing anything", "Reply to the email to confirm", "Forward it to a friend for advice"],
             "correct": 1},
            {"id": 1, "text": "You hover over a link and see 'http://secure-paypal-login.net'. Is this PayPal's real site?",
             "options": ["Yes — it says 'paypal' in the URL", "No — PayPal's domain is paypal.com, not secure-paypal-login.net", "Yes — it says 'secure'", "Cannot tell"],
             "correct": 1},
            {"id": 2, "text": "A colleague's email account sends you an unexpected attachment. What should you do?",
             "options": ["Open it — you know them", "Call them on a known number to confirm they sent it before opening", "Forward it to IT", "Delete it without checking"],
             "correct": 1},
            {"id": 3, "text": "Which combination best protects your accounts?",
             "options": ["Strong password only", "Same password + MFA", "Unique password per site + MFA + password manager", "Password hint stored in email"],
             "correct": 2},
            {"id": 4, "text": "Your CEO messages you on WhatsApp asking for an urgent gift card purchase. What is this?",
             "options": ["A legitimate request — it is the CEO", "A CEO fraud / BEC (Business Email Compromise) attack", "A phishing email", "A network intrusion"],
             "correct": 1},
        ]
    },
]

# Legacy topic-id aliases — maps old IDs stored in DB rows to new canonical IDs
# so existing TrainingProgress rows for old IDs still resolve correctly.
_LEGACY_ALIASES = {
    "phishing-basics":   "email-red-flags",
    "password-security": "credential-safety",
}

TOPIC_MAP = {t["id"]: t for t in TOPICS}
# Add legacy aliases pointing to the same topic dicts
for _old, _new in _LEGACY_ALIASES.items():
    if _new in TOPIC_MAP:
        TOPIC_MAP[_old] = TOPIC_MAP[_new]



# ── Get current user ────────────────────────────────────────
@training_bp.get("/api/user/training/me")
@jwt_required()
def get_me():
    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    progress_rows = {p.topic_id: p for p in user.training_progress}

    # Flat progress list — Dashboard.vue reads me.progress directly
    flat_progress = [p.to_dict() for p in user.training_progress]

    # Nested topics list — Training.vue reads data.topics[].progress
    topics_with_progress = [
        {**t, "progress": progress_rows[t["id"]].to_dict() if t["id"] in progress_rows else None}
        for t in TOPICS
    ]

    return jsonify({
        "id":           user.id,
        "fullName":     user.full_name,
        "email":        user.email,
        "department":   user.department,
        "totalPoints":  user.total_points,
        "currentBadge": user.current_badge,
        "riskScore":    user.risk_score,
        "createdAt":    user.created_at.isoformat() if user.created_at else None,
        # Flat list for Dashboard.vue (me.progress)
        "progress":     flat_progress,
        # Nested for Training.vue (data.topics[].progress)
        "topics":       topics_with_progress,
    }), 200



# ── Get training progress ───────────────────────────────────
@training_bp.get("/api/user/training/progress")
@jwt_required()
def get_progress():
    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    progress = {p.topic_id: p.to_dict() for p in user.training_progress}
    return jsonify({
        "topics":      [
            {**t, "progress": progress.get(t["id"])}
            for t in TOPICS
        ],
        "totalPoints": user.total_points,
        "riskScore":   user.risk_score,
        "badge":       user.current_badge,
    }), 200


# ── Start a topic ────────────────────────────────────────────
@training_bp.post("/api/user/training/topics/<topic_id>/start")
@jwt_required()
def start_topic(topic_id):
    if topic_id not in TOPIC_MAP:
        return jsonify({"error": "Topic not found"}), 404

    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    topic = TOPIC_MAP[topic_id]

    prog = TrainingProgress.query.filter_by(
        target_user_id=user.id, topic_id=topic_id
    ).first()

    if not prog:
        prog = TrainingProgress(
            target_user_id=user.id,
            topic_id=topic_id,
            topic_title=topic["title"],
            status="IN_PROGRESS",
        )
        db.session.add(prog)
        db.session.commit()

        # Record training started event (link to most recent click if available)
        ct = (
            CampaignTarget.query
            .filter_by(target_user_id=user.id)
            .order_by(CampaignTarget.clicked_at.desc())
            .first()
        )
        if ct and ct.campaign:
            db.session.add(SimulationEvent(
                campaign_id=ct.campaign_id,
                target_user_id=user.id,
                event_type=EventType.TRAINING_STARTED,
                tracking_token=ct.tracking_token,
            ))
            db.session.commit()

    return jsonify({
        "topicId":    topic_id,
        "topicTitle": topic["title"],
        "status":     prog.status,
        "questions":  topic["questions"],
    }), 200


# ── Submit quiz answers ──────────────────────────────────────
@training_bp.post("/api/user/training/topics/<topic_id>/submit")
@jwt_required()
def submit_quiz(topic_id):
    if topic_id not in TOPIC_MAP:
        return jsonify({"error": "Topic not found"}), 404

    user  = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    topic = TOPIC_MAP[topic_id]
    data  = request.get_json(silent=True) or {}
    answers: dict = data.get("answers", {})  # {question_index: chosen_option_index}

    questions    = topic["questions"]
    correct_count = 0
    wrong_qs      = []

    for q in questions:
        qid      = str(q["id"])
        chosen   = answers.get(qid, answers.get(q["id"]))
        if chosen == q["correct"]:
            correct_count += 1
        else:
            wrong_qs.append(qid)

    score  = int((correct_count / len(questions)) * 100)
    passed = score >= 70

    prog = TrainingProgress.query.filter_by(
        target_user_id=user.id, topic_id=topic_id
    ).first()

    if not prog:
        prog = TrainingProgress(
            target_user_id=user.id,
            topic_id=topic_id,
            topic_title=topic["title"],
        )
        db.session.add(prog)

    prog.attempts  = (prog.attempts or 0) + 1
    prog.score      = score
    prog.status     = "COMPLETED" if passed else "FAILED"
    prog.answers_json         = json.dumps(answers)
    prog.wrong_questions_json = json.dumps(wrong_qs)
    prog.updated_at = datetime.utcnow()

    if passed and not prog.completed_at:
        prog.completed_at = datetime.utcnow()
        # Award points
        points_earned     = topic.get("points", 100)
        user.total_points  = (user.total_points or 0) + points_earned
        user.risk_score    = max(0, (user.risk_score or 0) - 10)

        # Update badge
        if user.total_points >= 300:
            user.current_badge = "Security Champion 🏆"
        elif user.total_points >= 200:
            user.current_badge = "Phish Hunter 🎯"
        elif user.total_points >= 100:
            user.current_badge = "Security Aware ⭐"

        # Mark training complete on campaign target
        ct = (
            CampaignTarget.query
            .filter_by(target_user_id=user.id)
            .order_by(CampaignTarget.clicked_at.desc())
            .first()
        )
        if ct:
            if not ct.training_completed:
                ct.training_completed = True
                db.session.add(ct)
                c = ct.campaign
                c.trainings_completed = (c.trainings_completed or 0) + 1
                db.session.add(c)

            db.session.add(SimulationEvent(
                campaign_id=ct.campaign_id,
                target_user_id=user.id,
                event_type=EventType.TRAINING_COMPLETED,
                tracking_token=ct.tracking_token,
            ))

    db.session.commit()

    return jsonify({
        "score":       score,
        "passed":      passed,
        "correctCount": correct_count,
        "total":       len(questions),
        "wrongQuestions": wrong_qs,
        "status":      prog.status,
        "totalPoints": user.total_points,
        "badge":       user.current_badge,
    }), 200


# ── Leaderboard ──────────────────────────────────────────────
@training_bp.get("/api/user/leaderboard")
@jwt_required()
def leaderboard():
    # Scope to same organisation as the requesting user
    current_user = TargetUser.query.filter_by(email=get_jwt_identity()).first()
    admin_id = current_user.admin_id if current_user else None

    query = TargetUser.query
    if admin_id:
        query = query.filter_by(admin_id=admin_id)

    users = (
        query
        .order_by(TargetUser.total_points.desc())
        .limit(20)
        .all()
    )
    return jsonify([{
        "fullName":    u.full_name,
        "totalPoints": u.total_points,
        "badge":       u.current_badge or "Newcomer",
        "riskScore":   u.risk_score,
        "department":  u.department or "—",
    } for u in users]), 200



# ── User events history ──────────────────────────────────────
@training_bp.get("/api/user/events")
@jwt_required()
def user_events():
    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    events = (
        SimulationEvent.query
        .filter_by(target_user_id=user.id)
        .order_by(SimulationEvent.occurred_at.desc())
        .limit(50)
        .all()
    )
    return jsonify([e.to_dict() for e in events]), 200


# ── Change password ──────────────────────────────────────────
@training_bp.post("/api/user/change-password")
@jwt_required()
def change_password():
    from werkzeug.security import generate_password_hash, check_password_hash
    user = TargetUser.query.filter_by(email=get_jwt_identity()).first_or_404()
    data = request.get_json(silent=True) or {}
    current_pw = data.get("currentPassword", "")
    new_pw     = data.get("newPassword", "")

    if not check_password_hash(user.password, current_pw):
        return jsonify({"error": "Current password is incorrect"}), 400

    user.password = generate_password_hash(new_pw, method="pbkdf2:sha256", salt_length=16)
    db.session.commit()
    return jsonify({"message": "Password changed successfully"}), 200


# ── Token-based access (for email-linked training) ───────────
@training_bp.get("/api/user/training/token/<token>")
def training_by_token(token):
    """Allows victim to access training via their tracking token (no login needed)."""
    ct = CampaignTarget.query.filter_by(tracking_token=token).first()
    if not ct:
        return jsonify({"error": "Invalid token"}), 404
    user = ct.target_user
    # Return topics and user context
    progress = {p.topic_id: p.to_dict() for p in user.training_progress}
    return jsonify({
        "userId":  user.id,
        "email":   user.email,
        "topics":  [{**t, "progress": progress.get(t["id"])} for t in TOPICS],
        "token":   token,
    }), 200


# ── Token-based training start (called by TrainingSession.vue after phishing click) ──
@training_bp.post("/api/user/training/token/<token>/start")
def training_token_start(token):
    """Records that a victim started training after clicking the phishing link.
    No JWT required — victim arrives via email link."""
    ct = CampaignTarget.query.filter_by(tracking_token=token).first()
    if not ct:
        return jsonify({"error": "Invalid token"}), 404

    user = ct.target_user
    data = request.get_json(silent=True) or {}
    topic_id    = data.get("topicId", "")
    topic_title = data.get("topicTitle", topic_id)

    if topic_id:
        prog = TrainingProgress.query.filter_by(
            target_user_id=user.id, topic_id=topic_id
        ).first()
        if not prog:
            prog = TrainingProgress(
                target_user_id=user.id,
                topic_id=topic_id,
                topic_title=topic_title,
                status="IN_PROGRESS",
            )
            db.session.add(prog)

        db.session.add(SimulationEvent(
            campaign_id=ct.campaign_id,
            target_user_id=user.id,
            event_type=EventType.TRAINING_STARTED,
            tracking_token=token,
            ip_address=_client_ip(),
            user_agent=request.headers.get("User-Agent"),
        ))
        db.session.commit()

    return jsonify({"status": "ok", "topicId": topic_id}), 200


@training_bp.post("/api/user/training/token/<token>/complete")
def training_token_complete(token):
    """Records training completion via tracking token (no JWT required)."""
    ct = CampaignTarget.query.filter_by(tracking_token=token).first()
    if not ct:
        return jsonify({"error": "Invalid token"}), 404

    user = ct.target_user
    data = request.get_json(silent=True) or {}
    topic_id    = data.get("topicId", "")
    topic_title = data.get("topicTitle", topic_id)
    score       = int(data.get("score", 0))
    passed      = score >= 70

    prog = TrainingProgress.query.filter_by(
        target_user_id=user.id, topic_id=topic_id
    ).first()
    if not prog:
        prog = TrainingProgress(
            target_user_id=user.id,
            topic_id=topic_id,
            topic_title=topic_title,
        )
        db.session.add(prog)

    prog.attempts  = (prog.attempts or 0) + 1
    prog.score     = score
    prog.status    = "COMPLETED" if passed else "FAILED"
    prog.updated_at = datetime.utcnow()


    if passed and not prog.completed_at:
        prog.completed_at = datetime.utcnow()
        user.total_points  = (user.total_points  or 0) + 100
        user.risk_score    = max(0, (user.risk_score or 0) - 10)
        if user.total_points >= 300:
            user.current_badge = "Security Champion 🏆"
        elif user.total_points >= 200:
            user.current_badge = "Phish Hunter 🎯"
        elif user.total_points >= 100:
            user.current_badge = "Security Aware ⭐"

        if not ct.training_completed:
            ct.training_completed = True
            db.session.add(ct)
            c = ct.campaign
            c.trainings_completed = (c.trainings_completed or 0) + 1
            db.session.add(c)

        db.session.add(SimulationEvent(
            campaign_id=ct.campaign_id,
            target_user_id=user.id,
            event_type=EventType.TRAINING_COMPLETED,
            tracking_token=token,
            ip_address=_client_ip(),
            user_agent=request.headers.get("User-Agent"),
        ))
        db.session.add(user)

    db.session.commit()
    return jsonify({"score": score, "passed": passed, "totalPoints": user.total_points or 0}), 200

