"""NEWS2 Scale 1 scoring used by the demo backend."""


def _score(value, bands):
    for predicate, score in bands:
        if predicate(value):
            return score
    return 0


def score_vitals(vitals):
    """Return the authoritative NEWS2 total and per-parameter breakdown."""
    rr = float(vitals["respiration_rate"])
    spo2 = float(vitals["spo2"])
    sbp = float(vitals["systolic_bp"])
    pulse = float(vitals["pulse"])
    temperature = float(vitals["temperature"])

    breakdown = {
        "respiration_rate": _score(rr, [(lambda n: n <= 8, 3), (lambda n: n <= 11, 1), (lambda n: n <= 20, 0), (lambda n: n <= 24, 2), (lambda n: True, 3)]),
        "spo2": _score(spo2, [(lambda n: n <= 91, 3), (lambda n: n <= 93, 2), (lambda n: n <= 95, 1)]),
        "supplemental_oxygen": 2 if vitals.get("on_oxygen") else 0,
        "systolic_bp": _score(sbp, [(lambda n: n <= 90, 3), (lambda n: n <= 100, 2), (lambda n: n <= 110, 1), (lambda n: n <= 219, 0)]),
        "pulse": _score(pulse, [(lambda n: n <= 40, 3), (lambda n: n <= 50, 1), (lambda n: n <= 90, 0), (lambda n: n <= 110, 1), (lambda n: n <= 130, 2), (lambda n: True, 3)]),
        "consciousness": 0 if vitals.get("consciousness", "ALERT") == "ALERT" else 3,
        "temperature": _score(temperature, [(lambda n: n <= 35, 3), (lambda n: n <= 36, 1), (lambda n: n <= 38, 0), (lambda n: n <= 39, 1), (lambda n: True, 2)]),
    }
    return {"total": sum(breakdown.values()), "breakdown": breakdown}
