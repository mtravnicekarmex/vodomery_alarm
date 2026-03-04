from typing import Dict, Set
from modules.vodomery.db.models import VodomeryAnomalyEvent


# ---------------------------------------------------------
# 1️⃣ Základní defaultní policy (globální)
# ---------------------------------------------------------

REALTIME_POLICY: Dict[str, Set[str]] = {
    "SPIKE": {"HIGH", "CRITICAL"},
    "LONG_LEAK": {"MEDIUM", "HIGH", "CRITICAL"},
    "NIGHT_USAGE": {"MEDIUM", "HIGH", "CRITICAL"},
    "ZERO_FLOW": {"MEDIUM", "HIGH", "CRITICAL"},
}


# ---------------------------------------------------------
# 2️⃣ Hlavní rozhodovací funkce
# ---------------------------------------------------------

def should_send_realtime_alert(event: VodomeryAnomalyEvent) -> bool:
    """
    Rozhodne, zda má být odeslán realtime alert.
    Neřeší kanál, pouze ano/ne.
    """

    # bezpečnostní brzda
    if not event.is_active:
        return False

    if event.alert_sent:
        return False

    allowed_severities = REALTIME_POLICY.get(event.event_type)

    if not allowed_severities:
        return False

    return event.severity in allowed_severities