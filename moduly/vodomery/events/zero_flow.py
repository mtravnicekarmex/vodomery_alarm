from sqlalchemy import select
from sqlalchemy.orm import Session
from modules.vodomery.utils.time_utils import utc_now_naive
from modules.vodomery.db.models import *
from core.db.connect import engine_PG

engine = engine_PG()





ZERO_FLOW_THRESHOLD = 0.0001
ZERO_FLOW_OPEN_THRESHOLD = 96   # 24h při 15min intervalu
EVENT_TYPE = "ZERO_FLOW"


def process_zero_flow(
    session: Session,
    scores: list[VodomeryAnomalyScore],
    model_version: int,
):
    """
    Zpracuje ZERO_FLOW eventy nad již načtenými scores.
    """

    # -------------------------------------------------
    # 1️⃣ Načtení whitelistu
    # -------------------------------------------------
    whitelist_stmt = select(VodomeryZeroFlowWhitelist.identifikace)
    whitelist = set(session.execute(whitelist_stmt).scalars().all())

    # -------------------------------------------------
    # 2️⃣ Streak cache
    # -------------------------------------------------
    streaks: dict[str, int] = {}
    active_events: dict[str, VodomeryAnomalyEvent] = {}

    for s in scores:

        ident = s.identifikace

        # přeskočit whitelist
        if ident in whitelist:
            continue

        if ident not in streaks:
            streaks[ident] = 0

        active_event = active_events.get(ident)

        # -------------------------------------------------
        # ZERO FLOW CONDITION
        # -------------------------------------------------
        if s.deviation <= ZERO_FLOW_THRESHOLD:

            streaks[ident] += 1

            # otevření eventu
            if (
                not active_event
                and streaks[ident] >= ZERO_FLOW_OPEN_THRESHOLD
            ):

                new_event = VodomeryAnomalyEvent(
                    identifikace=ident,
                    event_type=EVENT_TYPE,
                    model_version=model_version,
                    start_time=s.date,
                    last_score_time=s.date,
                    end_time=None,
                    duration_minutes=0,
                    max_z_score=0,
                    avg_z_score=0,
                    total_deviation=0,
                    severity=_zero_flow_severity(streaks[ident]),
                    is_active=True,
                    resolved=False,
                )

                session.add(new_event)
                active_events[ident] = new_event

            # update otevřeného eventu
            elif active_event:

                active_event.last_score_time = s.date
                active_event.severity = _zero_flow_severity(
                    streaks[ident]
                )

        # -------------------------------------------------
        # FLOW RESUMED → CLOSE
        # -------------------------------------------------
        else:

            streaks[ident] = 0

            if active_event:
                _close_zero_flow_event(active_event, s.date)
                active_events.pop(ident, None)



def _close_zero_flow_event(
    event: VodomeryAnomalyEvent,
    end_time: datetime,
):
    event.is_active = False
    event.end_time = end_time
    event.resolved = True
    event.resolved_at = utc_now_naive()

    duration = (
        event.end_time - event.start_time
    ).total_seconds() / 60

    event.duration_minutes = int(duration)



def _zero_flow_severity(streak_count: int) -> str:
    """
    Severity podle délky trvání (intervaly).
    Při 15min intervalu:
    96 = 1 den
    """

    days = streak_count / 96

    if days >= 7:
        return "CRITICAL"
    elif days >= 3:
        return "HIGH"
    elif days >= 1:
        return "MEDIUM"
    else:
        return "LOW"