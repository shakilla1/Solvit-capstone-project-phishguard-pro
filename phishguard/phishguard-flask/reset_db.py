from app import create_app, db
from app.models import TargetUser, Campaign, CampaignTarget, SimulationEvent, TrainingProgress, Notification

app = create_app()

with app.app_context():
    print("Clearing database...")
    # Delete dependent data first
    SimulationEvent.query.delete()
    print("- Simulation events deleted")
    
    TrainingProgress.query.delete()
    print("- Training progress deleted")
    
    CampaignTarget.query.delete()
    print("- Campaign targets deleted")
    
    Notification.query.delete()
    print("- Notifications deleted")
    
    Campaign.query.delete()
    print("- Campaigns deleted")
    
    TargetUser.query.delete()
    print("- Target users deleted")
    
    db.session.commit()
    print("Database cleared successfully (Admin users and Templates preserved).")
