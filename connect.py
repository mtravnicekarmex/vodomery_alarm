from sqlalchemy import create_engine, URL
from decouple import config
from sqlalchemy.orm import sessionmaker



def signin_info_PG():
    return f"postgresql://{config('USER')}:{config('PASSWORD')}@{config('HOST')}:{config('PGPORT')}/{config('PGDATABASE')}"



def signin_info_MS():
    return URL.create(
        "mssql+pyodbc",
        username=config('USER'),
        password=config('PASSWORD'),
        host=config('HOST'),
        port=config('MSPORT'),
        database=config('MSDATABASE'),
        query={
            "driver": "ODBC Driver 18 for SQL Server",
            "Encrypt": "no"
        }
    )


""" engine pro připojení k databázi """


def engine_PG():
    return create_engine(
        signin_info_PG(),
        echo=False,
        pool_pre_ping=True,
        connect_args={"options": "-c timezone=UTC"},
    )


def engine_MS():
    return create_engine(signin_info_MS(), echo=False, pool_pre_ping=True)




def get_session_pg():
    engine = create_engine(signin_info_PG(), echo=False)
    SessionLocal = sessionmaker(bind=engine)

    return SessionLocal()

def get_session_ms():
    engine = create_engine(signin_info_MS(), echo=False)
    SessionLocal = sessionmaker(bind=engine)

    return SessionLocal()





SessionLocalPG = sessionmaker(bind=engine_PG())
SessionLocalMS = sessionmaker(bind=engine_MS())
