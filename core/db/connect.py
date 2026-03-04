from sqlalchemy import create_engine, URL
from sqlalchemy.orm import sessionmaker
from decouple import config


# =========================
# DATABASE URLS
# =========================

def build_pg_url():
    return (
        f"postgresql://"
        f"{config('PG_USER')}:{config('PG_PASSWORD')}@"
        f"{config('PG_HOST')}:{config('PG_PORT')}/"
        f"{config('PG_DATABASE')}"
    )


def build_ms_url():
    return URL.create(
        "mssql+pyodbc",
        username=config("MS_USER"),
        password=config("MS_PASSWORD"),
        host=config("MS_HOST"),
        port=config("MS_PORT"),
        database=config("MS_DATABASE"),
        query={
            "driver": "ODBC Driver 18 for SQL Server",
            "Encrypt": "no",
        },
    )


# =========================
# ENGINES (singleton)
# =========================

ENGINE_PG = create_engine(
    build_pg_url(),
    echo=False,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    connect_args={"options": "-c timezone=UTC"},
)

ENGINE_MS = create_engine(
    build_ms_url(),
    echo=False,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)


# =========================
# SESSION FACTORIES
# =========================

SessionLocalPG = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=ENGINE_PG,
)

SessionLocalMS = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=ENGINE_MS,
)


# =========================
# SESSION HELPERS
# =========================

def get_pg_session():
    return SessionLocalPG()


def get_ms_session():
    return SessionLocalMS()







#
# def signin_info_PG():
#     return f"postgresql://{config('USER')}:{config('PASSWORD')}@{config('HOST')}:{config('PGPORT')}/{config('PGDATABASE')}"
#
#
#
# def signin_info_MS():
#     return URL.create(
#         "mssql+pyodbc",
#         username=config('USER'),
#         password=config('PASSWORD'),
#         host=config('HOST'),
#         port=config('MSPORT'),
#         database=config('MSDATABASE'),
#         query={
#             "driver": "ODBC Driver 18 for SQL Server",
#             "Encrypt": "no"
#         }
#     )
#
#
# """ engine pro připojení k databázi """
#
#
# def engine_PG():
#     return create_engine(
#         signin_info_PG(),
#         echo=False,
#         pool_pre_ping=True,
#         connect_args={"options": "-c timezone=UTC"},
#     )
#
#
# def engine_MS():
#     return create_engine(signin_info_MS(), echo=False, pool_pre_ping=True)
#
#
#
#
# def get_session_pg():
#     engine = create_engine(signin_info_PG(), echo=False)
#     SessionLocal = sessionmaker(bind=engine)
#
#     return SessionLocal()
#
# def get_session_ms():
#     engine = create_engine(signin_info_MS(), echo=False)
#     SessionLocal = sessionmaker(bind=engine)
#
#     return SessionLocal()
#
#
#
#
#
# SessionLocalPG = sessionmaker(bind=engine_PG())
# SessionLocalMS = sessionmaker(bind=engine_MS())
