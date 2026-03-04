from sqlalchemy import select, insert, update
from sqlalchemy.orm import Session
from modules.vodomery.db.models import *
from core.db.connect import engine_PG
from modules.vodomery.utils.time_utils import utc_now_naive

engine = engine_PG()


def score_new_measurements(model_version: int = 1, batch_size: int = 5000):
    """
    Ultra-efektivní inkrementální scoring:

    - používá last_measurement_id (žádné NOT IN / JOIN)
    - čistý index scan přes PK
    - preload baseline profilů
    - bulk insert
    - aktualizace scoring state v jedné transakci
    """

    with Session(engine, autoflush=False, expire_on_commit=False) as session:

        # -------------------------------------------------
        # 1️⃣ Načti nebo inicializuj scoring state
        # -------------------------------------------------
        state = session.get(VodomeryScoringState, model_version)

        if state is None:
            state = VodomeryScoringState(
                model_version=model_version,
                last_measurement_id=0,
            )
            session.add(state)
            session.commit()

        last_id = state.last_measurement_id

        # -------------------------------------------------
        # 2️⃣ Preload baseline profilů (jen 1 dotaz)
        # -------------------------------------------------
        profiles = session.execute(
            select(VodomeryProfilesAnomaly).where(
                VodomeryProfilesAnomaly.model_version == model_version
            )
        ).scalars().all()

        if not profiles:
            print("No baseline profiles found.")
            return

        profile_cache = {
            (
                p.identifikace,
                p.interval_minutes,
                p.day_of_week,
                p.slot,
            ): p
            for p in profiles
        }

        # -------------------------------------------------
        # 3️⃣ Načti nové measurementy (čistý index scan)
        # -------------------------------------------------
        measurements = (
            session.query(Mereni_vodomery)
            .filter(
                Mereni_vodomery.id > last_id,
                Mereni_vodomery.synthetic.is_(False),
                Mereni_vodomery.platne.is_(True),
                Mereni_vodomery.reset_detected.is_(False),
                Mereni_vodomery.delta.is_not(None),
            )
            .order_by(Mereni_vodomery.id)
            .limit(batch_size)
            .all()
        )

        if not measurements:
            print("No new measurements to score.")
            return

        rows_to_insert = []
        max_processed_id = last_id

        # -------------------------------------------------
        # 4️⃣ Scoring (CPU operace, žádné další dotazy)
        # -------------------------------------------------
        for m in measurements:

            key = (
                m.identifikace,
                m.interval_minutes,
                m.day_of_week,
                m.slot,
            )

            profile = profile_cache.get(key)
            if not profile:
                continue

            deviation = m.delta - profile.median
            std = profile.std if profile.std > 0 else 0.0001
            z_score = deviation / std

            is_anomaly = (
                m.delta > profile.p90
                or m.delta < profile.p10
                or abs(z_score) > 3
            )

            if abs(z_score) > 5:
                severity = "CRITICAL"
            elif abs(z_score) > 3:
                severity = "HIGH"
            elif abs(z_score) > 2:
                severity = "MEDIUM"
            else:
                severity = "LOW"

            rows_to_insert.append(
                {
                    "measurement_id": m.id,
                    "identifikace": m.identifikace,
                    "date": m.date,
                    "actual_value": m.delta,
                    "expected_median": profile.median,
                    "expected_p10": profile.p10,
                    "expected_p90": profile.p90,
                    "deviation": deviation,
                    "z_score": z_score,
                    "is_anomaly": is_anomaly,
                    "severity": severity,
                    "model_version": model_version,
                }
            )

            max_processed_id = m.id

        # -------------------------------------------------
        # 5️⃣ Jedna transakce: insert + update state
        # -------------------------------------------------
        if rows_to_insert:

            session.execute(
                insert(VodomeryAnomalyScore),
                rows_to_insert,
            )

            session.execute(
                update(VodomeryScoringState)
                .where(VodomeryScoringState.model_version == model_version)
                .values(
                    last_measurement_id=max_processed_id,
                    updated_at=utc_now_naive(),
                )
            )

            session.commit()

        print(
            f"Scored {len(rows_to_insert)} measurements. "
            f"Last processed id: {max_processed_id}"
        )



# score_new_measurements(model_version=1, batch_size=50000)

