from sqlalchemy import select
from sqlalchemy.orm import Session
from modules.vodomery.utils.time_utils import utc_now_naive
from modules.vodomery.utils.anomaly_utils import severity_from_z
from modules.vodomery.db.models import VodomeryAnomalyScore, VodomeryAnomalyEvent, VodomeryEventState
from core.db.connect import engine_PG

engine = engine_PG()


OPEN_THRESHOLD = 3
CLOSE_THRESHOLD = 2
EVENT_TYPE = "LONG_LEAK"




def process_long_leak_events(
    model_version: int = 1,
    batch_size: int = 10000,
):

    with Session(engine, autoflush=False, expire_on_commit=False) as session:

        # -------------------------------------------------
        # 1️⃣ Event state
        # -------------------------------------------------
        state = session.get(VodomeryEventState, model_version)

        if state is None:
            state = VodomeryEventState(
                model_version=model_version,
                last_score_id=0,
            )
            session.add(state)
            session.commit()

        last_id = state.last_score_id

        # -------------------------------------------------
        # 2️⃣ Načti nové scores (SQLAlchemy 2.0)
        # -------------------------------------------------
        stmt_scores = (
            select(VodomeryAnomalyScore)
            .where(
                VodomeryAnomalyScore.id > last_id,
                VodomeryAnomalyScore.model_version == model_version,
            )
            .order_by(VodomeryAnomalyScore.id)
            .limit(batch_size)
        )

        scores = session.execute(stmt_scores).scalars().all()

        if not scores:
            print("No new scores.")
            return

        max_processed_id = scores[-1].id

        # -------------------------------------------------
        # 3️⃣ Prefetch aktivních eventů
        # -------------------------------------------------
        idents = {s.identifikace for s in scores}

        stmt_active = (
            select(VodomeryAnomalyEvent)
            .where(
                VodomeryAnomalyEvent.identifikace.in_(idents),
                VodomeryAnomalyEvent.event_type == EVENT_TYPE,
                VodomeryAnomalyEvent.model_version == model_version,
                VodomeryAnomalyEvent.is_active.is_(True),
            )
        )

        active_events = session.execute(stmt_active).scalars().all()

        active_event_cache = {
            e.identifikace: e for e in active_events
        }

        streaks: dict[str, dict[str, int]] = {}

        # -------------------------------------------------
        # 4️⃣ Hlavní smyčka
        # -------------------------------------------------
        for s in scores:

            ident = s.identifikace

            if ident not in streaks:
                streaks[ident] = {
                    "anomaly_count": 0,
                    "normal_count": 0,
                }

            streak = streaks[ident]
            active_event = active_event_cache.get(ident)

            # ================================
            # ANOMÁLIE
            # ================================
            if s.is_anomaly:

                streak["anomaly_count"] += 1
                streak["normal_count"] = 0

                # otevření eventu
                if not active_event and streak["anomaly_count"] >= OPEN_THRESHOLD:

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
                    active_event_cache[ident] = new_event

                # update eventu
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

            # ================================
            # NORMÁL
            # ================================
            else:

                streak["normal_count"] += 1
                streak["anomaly_count"] = 0

                if active_event and streak["normal_count"] >= CLOSE_THRESHOLD:

                    active_event.is_active = False
                    active_event.end_time = s.date
                    active_event.resolved = True
                    active_event.resolved_at = utc_now_naive()

                    duration = (
                        active_event.end_time - active_event.start_time
                    ).total_seconds() / 60

                    active_event.duration_minutes = int(duration)

                    active_event_cache.pop(ident, None)

        # -------------------------------------------------
        # 5️⃣ Update state
        # -------------------------------------------------
        state.last_score_id = max_processed_id
        state.updated_at = utc_now_naive()

        session.commit()

        print(
            f"Processed {len(scores)} scores. "
            f"Last score id: {max_processed_id}"
        )






