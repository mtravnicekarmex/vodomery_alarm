from sqlalchemy import create_engine, URL
from decouple import config
from sqlalchemy.orm import sessionmaker
from models import Mereni_vodomery, Vodomer_areal_Zarizeni_QGIS, Vodomer_SCVK_Zarizeni, VodomeryProfilesAnomaly, VodomeryAnomalyScore, VodomeryAnomalyEvent
from connect import engine_MS, engine_PG


print("CREATING TABLES >>>> ")

# Mereni_vodomery.__table__.create(bind=engine_PG(), checkfirst=True)

# VodomeryProfilesAnomaly.__table__.create(bind=engine_PG(), checkfirst=True)

# VodomeryAnomalyScore.__table__.create(bind=engine_PG(), checkfirst=True)

# VodomeryAnomalyEvent.__table__.create(bind=engine_PG(), checkfirst=True)

