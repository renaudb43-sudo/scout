from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv
from .db import init_db
from .ingest import run_enabled_sources
from .alerts import send_email_alerts


def job():
    run_enabled_sources()
    send_email_alerts()

if __name__ == "__main__":
    load_dotenv()
    init_db()
    scheduler = BlockingScheduler(timezone="Europe/Paris")
    scheduler.add_job(job, "interval", hours=6, max_instances=1, coalesce=True)
    job()
    scheduler.start()
