from datetime import datetime
from time import perf_counter
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from models import Mereni_vodomery, Vodomer_areal_Mereni, Vodomer_SCVK_Mereni
from connect import engine_MS, engine_PG

engine = engine_PG()
engine_ms = engine_MS()



def get_last_imported_recid(session, source_name):

    q = (
        select(func.max(Mereni_vodomery.source_recid))
        .where(Mereni_vodomery.zdroj == source_name)
    )

    return session.execute(q).scalar()



def fetch_from_ms_areal():

    t0 = perf_counter()
    with Session(engine) as pg_session:
        last_recid = get_last_imported_recid(pg_session, "AREAL")
    print(f"AREAL last_recid: {last_recid}")

    with Session(engine_ms) as ms_session:

        q = select(
            Vodomer_areal_Mereni.recid,
            Vodomer_areal_Mereni.identifikace,
            Vodomer_areal_Mereni.seriove_cislo,
            Vodomer_areal_Mereni.date,
            Vodomer_areal_Mereni.objem
        )

        if last_recid is not None:
            q = q.where(Vodomer_areal_Mereni.recid > last_recid)

        q = q.order_by(Vodomer_areal_Mereni.recid)

        rows = ms_session.execute(q).all()
        print(f"AREAL rows fetched: {len(rows)} in {perf_counter() - t0:.1f}s")

        result = []

        for r in rows:
            result.append({
                "recid": r.recid,
                "identifikace": r.identifikace,
                "seriove_cislo": r.seriove_cislo,
                "date": r.date,
                "objem": r.objem,
                "interval_minutes": 15,
            })

        return result



def fetch_from_ms_scvk():

    # 1️⃣ zjistíme poslední importovaný recid pro SCVK
    t0 = perf_counter()
    with Session(engine) as pg_session:
        last_recid = get_last_imported_recid(pg_session, "SCVK")
    print(f"SCVK last_recid: {last_recid}")

    # 2️⃣ načteme nová data z PG (SCVK je v PG)
    with Session(engine) as ms_session:

        q = select(
            Vodomer_SCVK_Mereni.recid,
            Vodomer_SCVK_Mereni.identifikace,
            Vodomer_SCVK_Mereni.seriove_cislo,
            Vodomer_SCVK_Mereni.date,
            Vodomer_SCVK_Mereni.objem
        )

        if last_recid is not None:
            q = q.where(Vodomer_SCVK_Mereni.recid > last_recid)

        q = q.order_by(Vodomer_SCVK_Mereni.recid)

        rows = ms_session.execute(q).all()
        print(f"SCVK rows fetched: {len(rows)} in {perf_counter() - t0:.1f}s")

        result = []

        for r in rows:
            result.append({
                "recid": r.recid,
                "identifikace": r.identifikace,
                "seriove_cislo": r.seriove_cislo,
                "date": r.date,
                "objem": r.objem,
                "interval_minutes": 20,
            })

        return result




# -------------------------------------------------
# Pomocné funkce
# -------------------------------------------------

def compute_slot(dt: datetime, interval_minutes: int) -> int:
    minutes_from_midnight = dt.hour * 60 + dt.minute
    return minutes_from_midnight // interval_minutes


def compute_day_of_week(dt: datetime) -> int:
    return dt.weekday()  # 0 = Monday


def is_night(dt: datetime) -> bool:
    # noční pásmo 22:00–05:59
    return dt.hour >= 22 or dt.hour < 6


# -------------------------------------------------
# Načtení posledních měření pro dotčené vodoměry
# -------------------------------------------------

def get_last_measurements(session, affected_idents):

    if not affected_idents:
        return {}

    subq = (
        select(
            Mereni_vodomery.identifikace,
            func.max(Mereni_vodomery.date).label("max_date")
        )
        .where(Mereni_vodomery.identifikace.in_(affected_idents))
        .group_by(Mereni_vodomery.identifikace)
        .subquery()
    )

    q = (
        select(Mereni_vodomery)
        .join(
            subq,
            (Mereni_vodomery.identifikace == subq.c.identifikace) &
            (Mereni_vodomery.date == subq.c.max_date)
        )
    )

    rows = session.execute(q).scalars().all()

    return {r.identifikace: r for r in rows}


# -------------------------------------------------
# Příprava řádků k insertu (včetně delta)
# -------------------------------------------------

def prepare_rows(session, new_rows, source_name):

    if not new_rows:
        return []

    affected_idents = {r["identifikace"] for r in new_rows}
    last_existing = get_last_measurements(session, affected_idents)

    # seřadit nové řádky podle identifikace + date
    new_rows.sort(key=lambda x: (x["identifikace"], x["date"]))

    previous_map = {
        ident: last_existing.get(ident)
        for ident in affected_idents
    }

    rows_to_insert = []

    for r in new_rows:
        ident = r["identifikace"]
        dt = r["date"]
        interval = r["interval_minutes"]
        objem = r["objem"]

        prev = previous_map.get(ident)

        # ----------------------------
        # Výpočet delta
        # ----------------------------
        if prev:
            if objem >= prev.objem:
                delta = objem - prev.objem
            else:
                # reset vodoměru
                delta = None
        else:
            delta = None  # první měření

        rows_to_insert.append({
            "source_recid": r["recid"],
            "identifikace": ident,
            "seriove_cislo": r["seriove_cislo"],
            "date": dt,
            "objem": objem,
            "delta": delta,
            "interval_minutes": interval,
            "day_of_week": compute_day_of_week(dt),
            "slot": compute_slot(dt, interval),
            "nocni_odber": is_night(dt),
            "platne": True,
            "zdroj": source_name,
        })

        # aktualizujeme previous_map pro další nové řádky stejného vodoměru
        previous_map[ident] = type("Tmp", (), {"objem": objem})

    return rows_to_insert


# -------------------------------------------------
# Import měření z jednoho zdroje
# -------------------------------------------------

def import_measurements(session, source_name, ms_rows):

    if not ms_rows:
        return []

    new_rows = filter_new_rows(session, source_name, ms_rows)

    if not new_rows:
        return []

    rows_to_insert = prepare_rows(session, new_rows, source_name)

    if not rows_to_insert:
        return []

    stmt = insert(Mereni_vodomery).values(rows_to_insert)
    # Avoid collisions when source data contains duplicate (identifikace, date, zdroj).
    stmt = stmt.on_conflict_do_nothing(
        index_elements=["identifikace", "date", "zdroj"]
    )

    session.execute(stmt)

    return rows_to_insert


def filter_new_rows(session, source_name, ms_rows):
    if not ms_rows:
        return []

    recids = {r["recid"] for r in ms_rows}
    if not recids:
        return []

    existing = (
        session.execute(
            select(Mereni_vodomery.source_recid)
            .where(
                Mereni_vodomery.zdroj == source_name,
                Mereni_vodomery.source_recid.in_(recids),
            )
        )
        .scalars()
        .all()
    )

    existing_set = set(existing)
    return [r for r in ms_rows if r["recid"] not in existing_set]




# -------------------------------------------------
# Hlavní běh importu
# -------------------------------------------------

def run_import():

    with Session(engine) as session:
        with session.begin():

            rows_areal = fetch_from_ms_areal()
            inserted_areal = import_measurements(session, "AREAL", rows_areal)
            print(f"AREAL inserted: {len(inserted_areal)}")

            rows_scvk = fetch_from_ms_scvk()
            inserted_scvk = import_measurements(session, "SCVK", rows_scvk)
            print(f"SCVK inserted: {len(inserted_scvk)}")


if __name__ == "__main__":
    run_import()
