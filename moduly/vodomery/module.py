from modules.vodomery.scoring.score_measurements import score_new_measurements
from modules.vodomery.events.event_engine import run_event_engine
from modules.vodomery.alerts.realtime_dispatcher import run_realtime_alerts
from modules.vodomery.alerts.reports.daily_report import run_daily_report


class VodomeryModule:

    name = "vodomery"

    def run_scoring(self, session):
        score_new_measurements(session)

    def run_events(self, session):
        run_event_engine(session)

    def run_realtime_alerts(self, session):
        run_realtime_alerts(session)

    def run_daily_report(self, session):
        run_daily_report(session)