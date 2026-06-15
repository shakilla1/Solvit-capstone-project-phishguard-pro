"""
APScheduler — runs processPendingEmails every 60 seconds.
Replaces Spring's @Scheduled(fixedDelay = 60_000).
"""
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

log = logging.getLogger(__name__)
_scheduler = None


def start_scheduler(app):
    global _scheduler
    if _scheduler and _scheduler.running:
        return  # already started (avoid double-start in debug reloader)

    _scheduler = BackgroundScheduler()
    _scheduler.add_job(
        func=lambda: _process_pending(app),
        trigger=IntervalTrigger(seconds=60),
        id="process_pending_emails",
        replace_existing=True,
    )
    _scheduler.start()
    log.info("APScheduler started — pending emails checked every 60s")


def _process_pending(app):
    """Send any campaign emails that are scheduled but not yet sent."""
    with app.app_context():
        from datetime import datetime
        from app import db
        from app.models import CampaignTarget, Campaign
        from app.email_service import send_phishing_email

        now = datetime.utcnow()
        pending = (
            CampaignTarget.query
            .filter(
                CampaignTarget.email_sent == False,
                CampaignTarget.scheduled_send_at != None,
                CampaignTarget.scheduled_send_at <= now,
            )
            .all()
        )

        for ct in pending:
            try:
                ok = send_phishing_email(ct)
                if ok:
                    ct.email_sent    = True
                    ct.email_sent_at = datetime.utcnow()
                    db.session.add(ct)

                    c = ct.campaign
                    c.emails_sent += 1
                    db.session.add(c)

                    db.session.commit()
                    log.info("Email sent to %s (campaign: %s)", ct.target_user.email, c.name)
            except Exception as exc:
                db.session.rollback()
                log.error("Scheduler failed for target %s: %s", ct.id, exc)
