from core.db.connect import *
# from core.scheduler import run_pipeline
#
# def main():
#
#     session = get_session()
#
#     run_pipeline(session)
#
#     session.close()
#
#
# if __name__ == "__main__":
#     main()

from moduly.vodomery.SCVK.SCVK_data_z_dotazu import SCVK_dotaz

print(SCVK_dotaz('SCVK_DV'))