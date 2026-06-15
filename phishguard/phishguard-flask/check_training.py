from app import create_app, db
from app.models import TrainingProgress, TargetUser, AdminUser
import json

app = create_app()
with app.app_context():
    # Check education progress API output
    print("=== Education Monitor Data ===")
    admin = AdminUser.query.first()
    users = TargetUser.query.filter_by(admin_id=admin.id).all()
    sessions = []
    for u in users:
        for p in u.training_progress:
            sessions.append({
                "user": u.full_name,
                "topic": p.topic_title,
                "topicId": p.topic_id,
                "status": p.status,
                "score": p.score,
                "attempts": p.attempts,
                "completedAt": str(p.completed_at)
            })
    print("Total sessions: %d" % len(sessions))
    for s in sessions:
        print("  %s | %s | %s | score=%s | attempts=%s" % (
            s["user"], s["topic"], s["status"], s["score"], s["attempts"]))

    print()
    print("=== Leaderboard Data ===")
    all_users = TargetUser.query.filter_by(admin_id=admin.id).order_by(TargetUser.total_points.desc()).all()
    for u in all_users:
        completed_count = TrainingProgress.query.filter_by(
            target_user_id=u.id, status="COMPLETED").count()
        scores = [p.score for p in u.training_progress if p.score is not None]
        avg_score = round(sum(scores) / len(scores)) if scores else 0
        print("  %s | pts=%s | badge=%s | risk=%s | completed=%s | avgScore=%s" % (
            u.full_name, u.total_points, u.current_badge, u.risk_score, completed_count, avg_score))

    print()
    print("=== Admin Leaderboard API fields check ===")
    # Simulate what the admin leaderboard endpoint returns
    from app.models import CampaignTarget, Campaign
    campaign_ids = [c.id for c in Campaign.query.filter_by(admin_id=admin.id).all()]
    for u in all_users:
        if u.total_points > 0 or True:  # show all
            clicks = CampaignTarget.query.filter_by(target_user_id=u.id, link_clicked=True).count()
            subs = CampaignTarget.query.filter_by(target_user_id=u.id, credentials_submitted=True).count()
            compl = TrainingProgress.query.filter_by(target_user_id=u.id, status="COMPLETED").count()
            scores = [p.score for p in u.training_progress if p.score is not None]
            avg = round(sum(scores)/len(scores)) if scores else 0
            print("  %s | pts=%s | clicks=%d | subs=%d | training_completed=%d | avgScore=%d" % (
                u.full_name, u.total_points, clicks, subs, compl, avg))
