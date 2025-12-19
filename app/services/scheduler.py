from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from flask import current_app
from app.config import settings

scheduler: BackgroundScheduler | None = None

def _daily_metrics_job():
    # You can place light, idempotent jobs here (e.g., cache warmup)
    current_app.logger.info("APScheduler: daily metrics job ran.")

def init_scheduler(app):
    global scheduler
    scheduler = BackgroundScheduler(timezone=settings.SCHEDULER_TIMEZONE)
    scheduler.add_job(_daily_metrics_job, CronTrigger(hour=9, minute=0))  # 09:00 daily
    scheduler.start()
    # Shut down with app
    @app.teardown_appcontext
    def shutdown(exception=None):
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=False)
