from sqlalchemy.orm import Session
from datetime import datetime
from modules.vodomery.utils.time_utils import utc_now_naive
from modules.vodomery.db.models import (VodomeryAnomalyScore, VodomeryAnomalyEvent)
from modules.vodomery.utils.anomaly_utils import severity_from_z
from core.db.connect import engine_PG

engine = engine_PG()


NIGHT_START = 22
NIGHT_END = 5

NIGHT_MIN_DELTA = 0.01
NIGHT_OPEN_THRESHOLD = 3
NIGHT_CLOSE_THRESHOLD = 2

EVENT_TYPE = "NIGHT_CONSUMPTION"


def is_night(hour: int) -> bool:
    return hour >= NIGHT_START or hour < NIGHT_END



def process_night_consumption(
    session: Session,
    scores: list[VodomeryAnomalyScore],
    model_version: int,
):
    """
    Zpracuje NIGHT_CONSUMPTION eventy nad již načtenými scores.
    Nepřepisuje state — to řeší unified engine.
    """

    streaks: dict[str, dict] = {}
    active_events: dict[str, VodomeryAnomalyEvent] = {}

    for s in scores:

        ident = s.identifikace
        hour = s.date.hour
        night = is_night(hour)

        if ident not in streaks:
            streaks[ident] = {
                "anomaly_count": 0,
                "normal_count": 0,
            }

        streak = streaks[ident]
        active_event = active_events.get(ident)

        # -------------------------------------------------
        # 🌙 Pokud je noc
        # -------------------------------------------------
        if night:

            # =============================
            # NOČNÍ ODBĚR
            # =============================
            if s.deviation > NIGHT_MIN_DELTA:

                streak["anomaly_count"] += 1
                streak["normal_count"] = 0

                # otevření eventu
                if not active_event and streak["anomaly_count"] >= NIGHT_OPEN_THRESHOLD:

                    new_event = VodomeryAnomalyEvent(
                        identifikace=ident,
                        event_type=EVENT_TYPE,
                        model_version=model_version,
                        start_time=s.date,
                        last_score_time=s.date,
                        end_time=None,
                        duration_minutes=0,
                        max_z_score=s.z_score,
                        avg_z_score=s.z_score,
                        total_deviation=s.deviation,
                        severity=severity_from_z(s.z_score),
                        is_active=True,
                        resolved=False,
                    )

                    session.add(new_event)
                    active_events[ident] = new_event

                # update otevřeného eventu
                elif active_event:

                    active_event.last_score_time = s.date
                    active_event.max_z_score = max(
                        active_event.max_z_score,
                        s.z_score,
                    )
                    active_event.total_deviation += s.deviation
                    active_event.severity = severity_from_z(
                        active_event.max_z_score
                    )

            # =============================
            # NOČNÍ KLID
            # =============================
            else:

                streak["normal_count"] += 1
                streak["anomaly_count"] = 0

                if active_event and streak["normal_count"] >= NIGHT_CLOSE_THRESHOLD:

                    _close_night_event(active_event, s.date)
                    active_events.pop(ident, None)

        # -------------------------------------------------
        # 🌅 Pokud je den → hard close
        # -------------------------------------------------
        else:

            # reset streak
            streak["anomaly_count"] = 0
            streak["normal_count"] = 0

            if active_event:
                _close_night_event(active_event, s.date)
                active_events.pop(ident, None)



def _close_night_event(event: VodomeryAnomalyEvent, end_time: datetime):

    event.is_active = False
    event.end_time = end_time
    event.resolved = True
    event.resolved_at = utc_now_naive()

    duration = (
        event.end_time - event.start_time
    ).total_seconds() / 60

    event.duration_minutes = int(duration)