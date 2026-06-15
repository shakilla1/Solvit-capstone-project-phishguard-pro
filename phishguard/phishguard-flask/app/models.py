"""
PhishGuard Pro — SQLAlchemy Models
Maps 1:1 to the original schema.sql
"""
from datetime import datetime, timezone
from app import db


# ─────────────────────────────────────────────────────────────
# Enums (stored as strings in SQLite / VARCHAR in MySQL)
# ─────────────────────────────────────────────────────────────
class Role:
    ADMIN = "ROLE_ADMIN"
    USER  = "ROLE_USER"

class Plan:
    FREE         = "FREE"
    PERSONAL     = "PERSONAL"
    STARTER      = "STARTER"
    PROFESSIONAL = "PROFESSIONAL"
    ENTERPRISE   = "ENTERPRISE"

class CampaignStatus:
    DRAFT     = "DRAFT"
    SCHEDULED = "SCHEDULED"
    ACTIVE    = "ACTIVE"
    PAUSED    = "PAUSED"
    COMPLETED = "COMPLETED"

class Difficulty:
    EASY   = "EASY"
    MEDIUM = "MEDIUM"
    HARD   = "HARD"

class EventType:
    EMAIL_SENT            = "EMAIL_SENT"
    EMAIL_OPENED          = "EMAIL_OPENED"
    LINK_CLICKED          = "LINK_CLICKED"
    CREDENTIALS_SUBMITTED = "CREDENTIALS_SUBMITTED"
    TRAINING_STARTED      = "TRAINING_STARTED"
    TRAINING_COMPLETED    = "TRAINING_COMPLETED"
    QUIZ_PASSED           = "QUIZ_PASSED"
    QUIZ_FAILED           = "QUIZ_FAILED"

class NotificationCategory:
    CAMPAIGN = "CAMPAIGN"
    LEARNING = "LEARNING"
    BILLING  = "BILLING"


# ─────────────────────────────────────────────────────────────
# Admin User
# ─────────────────────────────────────────────────────────────
class AdminUser(db.Model):
    __tablename__ = "admin_users"

    id                    = db.Column(db.Integer, primary_key=True)
    full_name             = db.Column(db.String(255), nullable=False)
    email                 = db.Column(db.String(255), nullable=False, unique=True)
    password              = db.Column(db.String(255), nullable=False)
    organisation_name     = db.Column(db.String(255), nullable=False)
    role                  = db.Column(db.String(50),  nullable=False, default=Role.ADMIN)
    plan                  = db.Column(db.String(50),  nullable=False, default=Plan.FREE)
    mfa_enabled           = db.Column(db.Boolean, default=False)
    mfa_secret            = db.Column(db.String(255))
    failed_login_attempts = db.Column(db.Integer, default=0)
    locked_until          = db.Column(db.DateTime)
    account_locked        = db.Column(db.Boolean, default=False)
    plan_expires_at       = db.Column(db.DateTime)
    plan_activated_at     = db.Column(db.DateTime)
    created_at            = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at            = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaigns    = db.relationship("Campaign", back_populates="admin", cascade="all, delete-orphan")
    target_users = db.relationship("TargetUser", back_populates="admin")
    notifications = db.relationship("Notification", foreign_keys="Notification.admin_id",
                                    back_populates="admin", cascade="all, delete-orphan")

    @property
    def is_locked(self):
        if not self.account_locked:
            return False
        if self.locked_until and datetime.utcnow() > self.locked_until:
            # Lock expired — auto-unlock
            self.account_locked = False
            self.failed_login_attempts = 0
            return False
        return True

    def to_dict(self):
        return {
            "id":               self.id,
            "fullName":         self.full_name,
            "email":            self.email,
            "organisationName": self.organisation_name,
            "role":             self.role,
            "plan":             self.plan,
            "mfaEnabled":       self.mfa_enabled,
            "createdAt":        self.created_at.isoformat() if self.created_at else None,
        }


# ─────────────────────────────────────────────────────────────
# Target User (employees being trained)
# ─────────────────────────────────────────────────────────────
class TargetUser(db.Model):
    __tablename__ = "target_users"

    id            = db.Column(db.Integer, primary_key=True)
    full_name     = db.Column(db.String(255), nullable=False)
    email         = db.Column(db.String(255), nullable=False, unique=True)
    department    = db.Column(db.String(255))
    password      = db.Column(db.String(255))
    risk_score    = db.Column(db.Integer, default=0)
    total_points  = db.Column(db.Integer, default=0)
    current_badge = db.Column(db.String(255))
    temp_password  = db.Column(db.String(255))   # held until first phishing click
    admin_id      = db.Column(db.Integer, db.ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    admin             = db.relationship("AdminUser", back_populates="target_users")
    campaign_targets  = db.relationship("CampaignTarget", back_populates="target_user", cascade="all, delete-orphan")
    simulation_events = db.relationship("SimulationEvent", back_populates="target_user")
    training_progress = db.relationship("TrainingProgress", back_populates="target_user", cascade="all, delete-orphan")
    notifications     = db.relationship("Notification", foreign_keys="Notification.target_user_id",
                                        back_populates="target_user", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id":           self.id,
            "fullName":     self.full_name,
            "email":        self.email,
            "department":   self.department,
            "riskScore":    self.risk_score,
            "totalPoints":  self.total_points,
            "currentBadge": self.current_badge,
            "createdAt":    self.created_at.isoformat() if self.created_at else None,
        }


# ─────────────────────────────────────────────────────────────
# Email Template
# ─────────────────────────────────────────────────────────────
class EmailTemplate(db.Model):
    __tablename__ = "email_templates"

    id                = db.Column(db.Integer, primary_key=True)
    name              = db.Column(db.String(255), nullable=False)
    category          = db.Column(db.String(100))
    difficulty        = db.Column(db.String(20))
    sender_name       = db.Column(db.String(255), nullable=False)
    sender_email      = db.Column(db.String(255), nullable=False)
    subject           = db.Column(db.String(500), nullable=False)
    html_body         = db.Column(db.Text, nullable=False)
    landing_page_type = db.Column(db.String(100))
    is_default        = db.Column(db.Boolean, default=True)
    admin_id          = db.Column(db.Integer, db.ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at        = db.Column(db.DateTime, default=datetime.utcnow)

    campaigns = db.relationship("Campaign", back_populates="template")

    def to_dict(self):
        # Templates without a landing_page_type (or explicitly 'none'/'click-only')
        # are click-only — victim is redirected straight to training after clicking.
        click_only_types = {'none', 'click-only', 'click_only', None, ''}
        requires_creds = (self.landing_page_type or '').lower().strip() not in click_only_types
        return {
            "id":                  self.id,
            "name":                self.name,
            "category":            self.category,
            "difficulty":          self.difficulty,
            "senderName":          self.sender_name,
            "senderEmail":         self.sender_email,
            "subject":             self.subject,
            "htmlBody":            self.html_body,
            "landingPageType":     self.landing_page_type,
            "requiresCredentials": requires_creds,
            "isDefault":           self.is_default,
            "adminId":             self.admin_id,
            "createdAt":           self.created_at.isoformat() if self.created_at else None,
        }


# ─────────────────────────────────────────────────────────────
# Campaign
# ─────────────────────────────────────────────────────────────
class Campaign(db.Model):
    __tablename__ = "campaigns"

    id                    = db.Column(db.Integer, primary_key=True)
    name                  = db.Column(db.String(255), nullable=False)
    description           = db.Column(db.Text)
    difficulty            = db.Column(db.String(20))
    status                = db.Column(db.String(30), nullable=False, default=CampaignStatus.DRAFT)
    admin_id              = db.Column(db.Integer, db.ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False)
    template_id           = db.Column(db.Integer, db.ForeignKey("email_templates.id", ondelete="SET NULL"))
    scheduled_start_at    = db.Column(db.DateTime)
    scheduled_end_at      = db.Column(db.DateTime)
    send_window_hours     = db.Column(db.Integer, default=48)
    auto_retest           = db.Column(db.Boolean, default=False)
    retest_interval_days  = db.Column(db.Integer, default=14)
    next_retest_at        = db.Column(db.DateTime)
    total_targets         = db.Column(db.Integer, default=0)
    emails_sent           = db.Column(db.Integer, default=0)
    emails_opened         = db.Column(db.Integer, default=0)
    links_clicked         = db.Column(db.Integer, default=0)
    credentials_submitted = db.Column(db.Integer, default=0)
    trainings_completed   = db.Column(db.Integer, default=0)
    launched_at           = db.Column(db.DateTime)
    completed_at          = db.Column(db.DateTime)
    created_at            = db.Column(db.DateTime, default=datetime.utcnow)

    admin    = db.relationship("AdminUser", back_populates="campaigns")
    template = db.relationship("EmailTemplate", back_populates="campaigns")
    targets  = db.relationship("CampaignTarget", back_populates="campaign", cascade="all, delete-orphan")
    events   = db.relationship("SimulationEvent", back_populates="campaign")

    def to_dict(self, include_targets=False):
        data = {
            "id":                   self.id,
            "name":                 self.name,
            "description":          self.description,
            "difficulty":           self.difficulty,
            "status":               self.status,
            "adminId":              self.admin_id,
            "templateId":           self.template_id,
            "templateName":         self.template.name if self.template else None,
            "sendWindowHours":      self.send_window_hours,
            "autoRetest":           self.auto_retest,
            "retestIntervalDays":   self.retest_interval_days,
            "totalTargets":         self.total_targets,
            "emailsSent":           self.emails_sent,
            "emailsOpened":         self.emails_opened,
            "linksClicked":         self.links_clicked,
            "credentialsSubmitted": self.credentials_submitted,
            "trainingsCompleted":   self.trainings_completed,
            "launchedAt":           self.launched_at.isoformat() if self.launched_at else None,
            "completedAt":          self.completed_at.isoformat() if self.completed_at else None,
            "scheduledStartAt":     self.scheduled_start_at.isoformat() if self.scheduled_start_at else None,
            "scheduledEndAt":       self.scheduled_end_at.isoformat() if self.scheduled_end_at else None,
            "createdAt":            self.created_at.isoformat() if self.created_at else None,
        }
        if include_targets:
            data["targets"] = [t.to_dict() for t in self.targets]
        return data


# ─────────────────────────────────────────────────────────────
# Campaign Target (junction: campaign ↔ target user)
# ─────────────────────────────────────────────────────────────
class CampaignTarget(db.Model):
    __tablename__ = "campaign_targets"

    id                    = db.Column(db.Integer, primary_key=True)
    campaign_id           = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    target_user_id        = db.Column(db.Integer, db.ForeignKey("target_users.id", ondelete="CASCADE"), nullable=False)
    tracking_token        = db.Column(db.String(255), nullable=False, unique=True)
    email_sent            = db.Column(db.Boolean, default=False)
    email_opened          = db.Column(db.Boolean, default=False)
    link_clicked          = db.Column(db.Boolean, default=False)
    credentials_submitted = db.Column(db.Boolean, default=False)
    training_completed    = db.Column(db.Boolean, default=False)
    email_sent_at         = db.Column(db.DateTime)
    clicked_at            = db.Column(db.DateTime)
    submitted_at          = db.Column(db.DateTime)
    scheduled_send_at     = db.Column(db.DateTime)

    campaign    = db.relationship("Campaign", back_populates="targets")
    target_user = db.relationship("TargetUser", back_populates="campaign_targets")

    def to_dict(self):
        return {
            "id":                   self.id,
            "campaignId":           self.campaign_id,
            "targetUserId":         self.target_user_id,
            "trackingToken":        self.tracking_token,
            "emailSent":            self.email_sent,
            "emailOpened":          self.email_opened,
            "linkClicked":          self.link_clicked,
            "credentialsSubmitted": self.credentials_submitted,
            "trainingCompleted":    self.training_completed,
            "emailSentAt":          self.email_sent_at.isoformat() if self.email_sent_at else None,
            "clickedAt":            self.clicked_at.isoformat() if self.clicked_at else None,
            "submittedAt":          self.submitted_at.isoformat() if self.submitted_at else None,
            "targetUser":           self.target_user.to_dict() if self.target_user else None,
        }


# ─────────────────────────────────────────────────────────────
# Simulation Event
# ─────────────────────────────────────────────────────────────
class SimulationEvent(db.Model):
    __tablename__ = "simulation_events"

    id                      = db.Column(db.Integer, primary_key=True)
    campaign_id             = db.Column(db.Integer, db.ForeignKey("campaigns.id", ondelete="SET NULL"))
    target_user_id          = db.Column(db.Integer, db.ForeignKey("target_users.id", ondelete="SET NULL"))
    event_type              = db.Column(db.String(50), nullable=False)
    tracking_token          = db.Column(db.String(255))
    ip_address              = db.Column(db.String(100))
    user_agent              = db.Column(db.Text)
    captured_username       = db.Column(db.String(255))
    captured_password_hash  = db.Column(db.String(255))
    captured_password_masked= db.Column(db.String(255))
    landing_page_type       = db.Column(db.String(100))
    occurred_at             = db.Column(db.DateTime, default=datetime.utcnow)

    campaign    = db.relationship("Campaign", back_populates="events")
    target_user = db.relationship("TargetUser", back_populates="simulation_events")

    def to_dict(self):
        return {
            "id":                   self.id,
            "campaignId":           self.campaign_id,
            "targetUserId":         self.target_user_id,
            "eventType":            self.event_type,
            "trackingToken":        self.tracking_token,
            "ipAddress":            self.ip_address,
            "capturedUsername":     self.captured_username,
            "capturedPasswordMasked": self.captured_password_masked,
            "landingPageType":      self.landing_page_type,
            "occurredAt":           self.occurred_at.isoformat() if self.occurred_at else None,
            "targetUser":           self.target_user.to_dict() if self.target_user else None,
        }


# ─────────────────────────────────────────────────────────────
# Training Progress
# ─────────────────────────────────────────────────────────────
class TrainingProgress(db.Model):
    __tablename__ = "training_progress"
    __table_args__ = (db.UniqueConstraint("target_user_id", "topic_id", name="uq_user_topic"),)

    id                  = db.Column(db.Integer, primary_key=True)
    target_user_id      = db.Column(db.Integer, db.ForeignKey("target_users.id", ondelete="CASCADE"), nullable=False)
    topic_id            = db.Column(db.String(100), nullable=False)
    topic_title         = db.Column(db.String(255), nullable=False)
    status              = db.Column(db.String(50), default="NOT_STARTED")
    score               = db.Column(db.Integer)
    attempts            = db.Column(db.Integer, default=0)
    answers_json        = db.Column(db.Text)
    wrong_questions_json= db.Column(db.Text)
    started_at          = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at          = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at        = db.Column(db.DateTime)

    target_user = db.relationship("TargetUser", back_populates="training_progress")

    def to_dict(self):
        return {
            "id":          self.id,
            "topicId":     self.topic_id,
            "topicTitle":  self.topic_title,
            "status":      self.status,
            "score":       self.score,
            "attempts":    self.attempts,
            "startedAt":   self.started_at.isoformat() if self.started_at else None,
            "completedAt": self.completed_at.isoformat() if self.completed_at else None,
        }


# ─────────────────────────────────────────────────────────────
# Notification
# ─────────────────────────────────────────────────────────────
class Notification(db.Model):
    __tablename__ = "notifications"

    id             = db.Column(db.Integer, primary_key=True)
    admin_id       = db.Column(db.Integer, db.ForeignKey("admin_users.id", ondelete="CASCADE"))
    target_user_id = db.Column(db.Integer, db.ForeignKey("target_users.id", ondelete="CASCADE"))
    category       = db.Column(db.String(30), nullable=False)
    title          = db.Column(db.String(255), nullable=False)
    message        = db.Column(db.Text, nullable=False)
    action_url     = db.Column(db.String(500))
    read           = db.Column(db.Boolean, default=False)
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)

    admin       = db.relationship("AdminUser", foreign_keys=[admin_id], back_populates="notifications")
    target_user = db.relationship("TargetUser", foreign_keys=[target_user_id], back_populates="notifications")

    def to_dict(self):
        return {
            "id":          self.id,
            "adminId":     self.admin_id,
            "category":    self.category,
            "title":       self.title,
            "message":     self.message,
            "actionUrl":   self.action_url,
            "read":        self.read,
            "createdAt":   self.created_at.isoformat() if self.created_at else None,
        }


# ─────────────────────────────────────────────────────────────
# Refresh Token
# ─────────────────────────────────────────────────────────────
class RefreshToken(db.Model):
    __tablename__ = "refresh_tokens"

    id          = db.Column(db.Integer, primary_key=True)
    token       = db.Column(db.String(512), nullable=False, unique=True)
    admin_email = db.Column(db.String(255))
    user_email  = db.Column(db.String(255))
    expires_at  = db.Column(db.DateTime, nullable=False)
    revoked     = db.Column(db.Boolean, default=False)
