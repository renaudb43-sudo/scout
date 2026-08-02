import os, smtplib, logging
from email.message import EmailMessage
from sqlalchemy import select
from .db import SessionLocal, Listing

logger = logging.getLogger(__name__)


def get_alert_candidates(threshold: float | None = None) -> list[Listing]:
    threshold = threshold or float(os.getenv("SCOUT_SCORE_THRESHOLD", "80"))
    with SessionLocal() as db:
        items = list(db.scalars(select(Listing).where(Listing.score >= threshold, Listing.alerted.is_(False)).order_by(Listing.score.desc())).all())
        logger.info("Found alert candidates", extra={"threshold": threshold, "count": len(items)})
        return items


def send_email_alerts() -> int:
    if os.getenv("SCOUT_EMAIL_ENABLED", "false").lower() != "true":
        logger.info("Email alerts disabled by SCOUT_EMAIL_ENABLED")
        return 0
    items = get_alert_candidates()
    if not items:
        logger.info("No alert candidates to send")
        return 0
    msg = EmailMessage()
    msg["Subject"] = f"Scout : {len(items)} opportunité(s) prioritaire(s)"
    msg["From"] = os.environ["SCOUT_EMAIL_FROM"]
    msg["To"] = os.environ["SCOUT_EMAIL_TO"]
    body = []
    for x in items:
        body.append(f"{x.score}/100 — {x.title}\n{x.price:.0f} € — {x.location}\n{x.url}\n")
    msg.set_content("\n".join(body))
    try:
        with smtplib.SMTP(os.environ["SCOUT_SMTP_HOST"], int(os.getenv("SCOUT_SMTP_PORT", "587"))) as smtp:
            smtp.starttls()
            smtp.login(os.environ["SCOUT_SMTP_USER"], os.environ["SCOUT_SMTP_PASSWORD"])
            smtp.send_message(msg)
    except Exception as exc:
        logger.exception("SMTP error while sending alerts")
        return 0

    with SessionLocal() as db:
        for item in items:
            obj = db.get(Listing, item.id)
            obj.alerted = True
        db.commit()
    logger.info("Sent email alerts", extra={"count": len(items)})
    return len(items)
