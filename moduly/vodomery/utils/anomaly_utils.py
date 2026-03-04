# anomaly_utils.py

def severity_from_z(z: float) -> str:
    """
    Mapuje absolutní hodnotu z-score na severity úroveň.
    """
    z = abs(z)

    if z >= 6:
        return "CRITICAL"
    elif z >= 4:
        return "HIGH"
    elif z >= 3:
        return "MEDIUM"
    return "LOW"