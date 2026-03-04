from db.connect import SessionLocalPG
from db.models import Vodomer_SCVK_Mereni, Vodomer_SCVK_Zarizeni
from sqlalchemy import select



def get_last_db_date(seriove_cislo):
    stmt = (
        select(Vodomer_SCVK_Mereni.date)
        .where(Vodomer_SCVK_Mereni.seriove_cislo == seriove_cislo)
        .order_by(Vodomer_SCVK_Mereni.date.desc())
        .limit(1)
    )

    with SessionLocalPG() as session:
        return session.execute(stmt).scalar_one_or_none()



def get_vypis_pro_vodomer_SCVK(seriove_cislo):
    stmt = (
        select(
            Vodomer_SCVK_Mereni.date,
            Vodomer_SCVK_Mereni.objem
        )
        .where(Vodomer_SCVK_Mereni.seriove_cislo == seriove_cislo)
        .order_by(Vodomer_SCVK_Mereni.date.asc())
    )

    with SessionLocalPG() as session:
        results = session.execute(stmt).all()

    return [
        (date.strftime("%Y-%m-%d %H:%M"), objem)
        for date, objem in results
    ]



def get_vypis_pro_vodomer_SCVK_zarizeni(seriove_cislo):
    stmt = (
        select(
            Vodomer_SCVK_Mereni.seriove_cislo,
            Vodomer_SCVK_Zarizeni.identifikace,
            Vodomer_SCVK_Mereni.objem,
            Vodomer_SCVK_Mereni.date
        )
        .join(
            Vodomer_SCVK_Zarizeni,
            Vodomer_SCVK_Mereni.seriove_cislo == Vodomer_SCVK_Zarizeni.seriove_cislo
        )
        .where(Vodomer_SCVK_Mereni.seriove_cislo == seriove_cislo)
        .order_by(Vodomer_SCVK_Mereni.date.asc())
    )

    with SessionLocalPG() as session:
        results = session.execute(stmt).all()

    return [
        (
            seriove,
            identifikace,
            objem,
            date.strftime("%Y-%m-%d %H:%M")
        )
        for seriove, identifikace, objem, date in results
    ]



def get_vypis_pro_vodomer_SCVK_datum(seriove_cislo, start_date=None, end_date=None):
    stmt = (
        select(
            Vodomer_SCVK_Mereni.seriove_cislo,
            Vodomer_SCVK_Zarizeni.identifikace,
            Vodomer_SCVK_Mereni.objem,
            Vodomer_SCVK_Mereni.date
        )
        .join(
            Vodomer_SCVK_Zarizeni,
            Vodomer_SCVK_Mereni.seriove_cislo == Vodomer_SCVK_Zarizeni.seriove_cislo
        )
        .where(Vodomer_SCVK_Mereni.seriove_cislo == seriove_cislo)
    )

    if start_date:
        stmt = stmt.where(Vodomer_SCVK_Mereni.date >= start_date)
    if end_date:
        stmt = stmt.where(Vodomer_SCVK_Mereni.date <= end_date)

    stmt = stmt.order_by(Vodomer_SCVK_Mereni.date.asc())

    with SessionLocalPG() as session:
        results = session.execute(stmt).all()

    return [
        (
            seriove,
            identifikace,
            objem,
            date.strftime("%Y-%m-%d %H:%M")
        )
        for seriove, identifikace, objem, date in results
    ]
