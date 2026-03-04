from sqlalchemy import select
from sqlalchemy.orm import Session
from modules.vodomery.utils.time_utils import utc_now_naive
from modules.vodomery.db.models import VodomeryAnomalyScore, VodomeryEventState
from modules.vodomery.events.long_leak import process_long_leak_events
from modules.vodomery.events.spike import process_spike_events
from modules.vodomery.events.night import process_night_consumption
from modules.vodomery.events.zero_flow import process_zero_flow


BATCH_SIZE = 10000


def run_event_engine(
    session: Session,
    model_version: int,
):
    # -------------------------------------------------
    # 1️⃣ Load state
    # -------------------------------------------------
    state = session.get(VodomeryEventState, model_version)

    if state is None:
        state = VodomeryEventState(
            model_version=model_version,
            last_score_id=0,
        )
        session.add(state)
        session.flush()

    # -------------------------------------------------
    # 2️⃣ Load new scores
    # -------------------------------------------------
    stmt = (
        select(VodomeryAnomalyScore)
        .where(
            VodomeryAnomalyScore.id > state.last_score_id,
            VodomeryAnomalyScore.model_version == model_version,
        )
        .order_by(VodomeryAnomalyScore.id)
        .limit(BATCH_SIZE)
    )

    scores = session.execute(stmt).scalars().all()

    if not scores:
        return 0

    # -------------------------------------------------
    # 3️⃣ Process all event types
    # -------------------------------------------------
    process_long_leak_events(session, scores, model_version)
    process_spike_events(session, scores, model_version)
    process_night_consumption(session, scores, model_version)
    process_zero_flow(session, scores, model_version)

    # -------------------------------------------------
    # 4️⃣ Update state once
    # -------------------------------------------------
    state.last_score_id = scores[-1].id
    state.updated_at = utc_now_naive()

    session.commit()

    return len(scores)