import sys
from core.module_registry import REGISTERED_MODULES
from core.db.connect import get_pg_session
import json
import threading
import os
import traceback
import time
import logging
from logging.handlers import TimedRotatingFileHandler
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_MISSED, EVENT_JOB_EXECUTED










# -------------------------
# Logger
# -------------------------
def setup_logging():
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )

    # --- Console handler ---
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # --- File handler (rotace každý den, uchová 14 dní) ---
    file_handler = TimedRotatingFileHandler(
        "scheduler.log",
        when="midnight",
        interval=1,
        backupCount=14,
        encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    # potlačí SQLAlchemy spam
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

    return logging.getLogger(__name__)


logger = setup_logging()



# -------------------------
# Lock
# -------------------------
lock = threading.Lock()

# -------------------------
# Job listeners
# -------------------------
def job_success_listener(event):
    logger.info(
        "JOB SUCCESS | id=%s | scheduled=%s",
        event.job_id,
        event.scheduled_run_time
    )


def job_error_listener(event):
    if event.exception:
        error_text = "".join(
                        traceback.format_exception(
                            type(event.exception),
                            event.exception,
                            event.exception.__traceback__
                        )
                    )

        logger.exception(
            "JOB ERROR | id=%s | scheduled=%s",
            event.job_id,
            event.scheduled_run_time
        )

        send_email_outlook(
            email_receiver='m.travnicek@armex.cz',
            sender_alias=config('O_EMAIL_ALARM'),
            subject=f"[ALERT] Job {event.job_id} spadl",
            body=f"""
Job ID: {event.job_id}
Naplánovaný čas: {event.scheduled_run_time}

Traceback:
{error_text}
"""
        )

    elif event.code == EVENT_JOB_MISSED:
        logger.error(
            "JOB MISSED | id=%s | scheduled=%s",
            event.job_id,
            event.scheduled_run_time
        )

        send_email_outlook(
            email_receiver='m.travnicek@armex.cz',
            sender_alias=config('O_EMAIL_ALARM'),
            subject=f"[ALERT] Job {event.job_id} nebyl spuštěn",
            body=f"""
Job ID: {event.job_id}
Naplánovaný čas: {event.scheduled_run_time}
Důvod: job byl zmeškán (misfire).
"""
        )





# -------------------------
# Definice jednotlivých funkcí
# -------------------------
@locked_job
def full_platform_pipeline():

    session = get_pg_session()

    try:
        logger.info("PLATFORM PIPELINE START")

        for module in REGISTERED_MODULES:

            logger.info("Module start: %s", module.name)

            module.run_scoring(session)
            module.run_events(session)
            module.run_realtime_alerts(session)

            logger.info("Module done: %s", module.name)

        session.commit()
        logger.info("PLATFORM PIPELINE DONE")

    except Exception:
        session.rollback()
        logger.exception("PLATFORM PIPELINE FAILED")
        raise
    finally:
        session.close()



def SOFTLINK_save_to_database_all():
    SOFTLINK_to_database_mereni(SOFTLINK_dotaz())



def daily_web_monitor_job():
    session = get_session_pg()
    monitory = session.query(Monitor).all()
    had_error = False

    try:
        for monitor in monitory:
            try:
                vyrazy = json.loads(monitor.vyrazy)
                if not vyrazy:
                    monitor.last_run = datetime.now()
                    session.commit()
                    continue

                # Hledání nových výskytů
                nove_vyskyt = hledat_nove_vyskyt(monitor, vyrazy, session)

                # Aktualizace last_run vždy
                monitor.last_run = datetime.now()

                if nove_vyskyt:
                    # Připrav seznam pro email
                    vyskyt_list = [
                        (vyraz, snippet, odkaz)
                        for vyraz, snippet, odkaz in nove_vyskyt
                    ]

                    # Odeslání emailu
                    poslat_email_html_vyraz(
                        monitor.email,
                        f"Nový výskyt na {monitor.url}",
                        vyskyt_list
                    )

                    # Označit právě přidané výsledky jako notified=True
                    now = datetime.now()
                    session.query(Result).filter(
                        Result.monitor_id == monitor.id,
                        Result.notified == False,
                        Result.datum <= now
                    ).update({"notified": True}, synchronize_session=False)

                    logger.info(f'Nové výskyty na "{monitor.url}": {len(nove_vyskyt)}')

                session.commit()

            except Exception:
                had_error = True
                logger.exception(f"Monitor selhal: {monitor.url}")

    finally:
        session.close()

    if had_error:
        raise RuntimeError("Některé monitory selhaly")

    logger.info("Web monitor job dokončen")












