from sqlalchemy import select
from sqlalchemy.orm import Session
from modules.vodomery.utils.time_utils import utc_now_naive
from modules.vodomery.db.models import VodomeryAnomalyScore, VodomeryAnomalyEvent, VodomeryEventState
from modules.vodomery.utils.anomaly_utils import severity_from_z
from core.db.connect import engine_PG

engine = engine_PG()


SPIKE_Z_THRESHOLD = 6.0
EVENT_TYPE = "SPIKE"


def process_spike_events(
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
        # 2️⃣ Načti nové scores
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
            print("No new scores for SPIKE.")
            return

        max_processed_id = scores[-1].id

        # -------------------------------------------------
        # 3️⃣ Vyber jen spike scores
        # -------------------------------------------------
        spike_scores = [
            s for s in scores
            if abs(s.z_score) >= SPIKE_Z_THRESHOLD
        ]

        if not spike_scores:
            state.last_score_id = max_processed_id
            state.updated_at = utc_now_naive()
            session.commit()
            return

        # -------------------------------------------------
        # 4️⃣ Ochrana proti duplicitě
        # -------------------------------------------------
        spike_keys = [
            (s.identifikace, s.date)
            for s in spike_scores
        ]

        stmt_existing = (
            select(VodomeryAnomalyEvent)
            .where(
                VodomeryAnomalyEvent.model_version == model_version,
                VodomeryAnomalyEvent.event_type == EVENT_TYPE,
                VodomeryAnomalyEvent.start_time.in_(
                    [s.date for s in spike_scores]
                ),
                VodomeryAnomalyEvent.identifikace.in_(
                    [s.identifikace for s in spike_scores]
                ),
            )
        )

        existing_events = session.execute(stmt_existing).scalars().all()

        existing_keys = {
            (e.identifikace, e.start_time)
            for e in existing_events
        }

        # -------------------------------------------------
        # 5️⃣ Vytvoření SPIKE eventů
        # -------------------------------------------------
        for s in spike_scores:

            key = (s.identifikace, s.date)

            if key in existing_keys:
                continue

            event = VodomeryAnomalyEvent(
                identifikace=s.identifikace,
                event_type=EVENT_TYPE,
                model_version=model_version,
                start_time=s.date,
                last_score_time=s.date,
                end_time=s.date,
                duration_minutes=0,
                max_z_score=s.z_score,
                avg_z_score=s.z_score,
                total_deviation=s.deviation,
                severity=severity_from_z(s.z_score),
                is_active=False,
                resolved=True,
                resolved_at=utc_now_naive()
            )

            session.add(event)

        # -------------------------------------------------
        # 6️⃣ Update state
        # -------------------------------------------------
        state.last_score_id = max_processed_id
        state.updated_at = utc_now_naive()

        session.commit()

        print(
            f"SPIKE processed {len(spike_scores)} spikes "
            f"from {len(scores)} scores."
        )