"""
Sentinel Clinical Copilot

Deterministic, context-grounded Copilot for the Sentinel ICU demo.

IMPORTANT:
This is an educational/demo system.
It is NOT a medical device and does not provide diagnosis
or treatment instructions.
"""


# ============================================================
# SAFE NUMBER CONVERSION
# ============================================================

def _number(value, default=None):
    """Safely convert a value to float."""

    try:
        if value is None:
            return default

        return float(value)

    except (TypeError, ValueError):
        return default


# ============================================================
# VITALS FORMATTER
# ============================================================

def _vitals_line(vitals):
    """Convert vital signs into readable text."""

    if not vitals:
        return "No current observations are available."

    spo2 = vitals.get("spo2", "not recorded")
    pulse = vitals.get("pulse", "not recorded")
    rr = vitals.get(
        "respiration_rate",
        "not recorded"
    )

    systolic = vitals.get(
        "systolic_bp",
        "not recorded"
    )

    diastolic = vitals.get(
        "diastolic_bp",
        "not recorded"
    )

    temperature = vitals.get(
        "temperature",
        "not recorded"
    )

    oxygen = vitals.get("on_oxygen")

    oxygen_text = ""

    if oxygen is True:
        oxygen_text = " on supplemental oxygen"
    elif oxygen is False:
        oxygen_text = " on room air"

    return (
        f"SpO2 {spo2}%{oxygen_text}, "
        f"HR {pulse} bpm, "
        f"RR {rr}/min, "
        f"BP {systolic}/{diastolic} mmHg, "
        f"temperature {temperature} C"
    )


# ============================================================
# DETERIORATION DRIVERS
# ============================================================

def _drivers(patient, vitals):
    """Identify important recorded deterioration drivers."""

    reasons = []

    if not vitals:
        return reasons

    spo2 = _number(vitals.get("spo2"))
    pulse = _number(vitals.get("pulse"))
    rr = _number(vitals.get("respiration_rate"))
    systolic = _number(
        vitals.get("systolic_bp")
    )
    temperature = _number(
        vitals.get("temperature")
    )

    if spo2 is not None and spo2 < 92:
        reasons.append(
            "SpO2 is critically low"
        )

    elif spo2 is not None and spo2 < 94:
        reasons.append(
            "SpO2 is below the usual target range"
        )

    if pulse is not None and pulse > 120:
        reasons.append(
            "heart rate is significantly elevated"
        )

    elif pulse is not None and pulse > 110:
        reasons.append(
            "heart rate is elevated"
        )

    if rr is not None and rr >= 25:
        reasons.append(
            "respiratory rate is elevated"
        )

    elif rr is not None and rr > 20:
        reasons.append(
            "respiratory rate is above normal"
        )

    if systolic is not None and systolic <= 90:
        reasons.append(
            "systolic blood pressure is low"
        )

    if temperature is not None and temperature >= 39.1:
        reasons.append(
            "temperature is critically elevated"
        )

    deterioration = _number(
        patient.get("deterioration_index"),
        0
    )

    if deterioration >= 70:
        reasons.append(
            "the demo deterioration index indicates high concern"
        )

    return reasons


# ============================================================
# CHANGE DETECTION
# ============================================================

def _change_lines(previous, current):
    """Compare previous and current observations."""

    if not previous or not current:
        return [
            "Insufficient historical data to calculate a reliable change."
        ]

    fields = [
        ("SpO2", "spo2", "%"),
        ("Heart rate", "pulse", " bpm"),
        (
            "Respiratory rate",
            "respiration_rate",
            "/min"
        ),
        (
            "Systolic blood pressure",
            "systolic_bp",
            " mmHg"
        ),
        (
            "Temperature",
            "temperature",
            " C"
        ),
    ]

    lines = []

    for label, key, unit in fields:

        old = _number(previous.get(key))
        new = _number(current.get(key))

        if old is None or new is None:
            continue

        delta = new - old

        if delta > 0:
            direction = "increased"
        elif delta < 0:
            direction = "decreased"
        else:
            direction = "unchanged"

        lines.append(
            f"{label}: "
            f"{old:g}{unit} → "
            f"{new:g}{unit} "
            f"({direction}, change {abs(delta):g}{unit})"
        )

    if not lines:
        return [
            "Insufficient historical data to calculate a reliable change."
        ]

    return lines


# ============================================================
# SUMMARY
# ============================================================

def _summary(patient):
    """Create patient summary."""

    current = patient.get(
        "latest_vitals"
    ) or {}

    news2 = patient.get(
        "news2_total"
    )

    risk = patient.get(
        "risk_band",
        "LOW"
    )

    deterioration = patient.get(
        "deterioration_index",
        "not available"
    )

    reasons = _drivers(
        patient,
        current
    )

    name = patient.get(
        "name",
        "Patient"
    )

    age = patient.get(
        "age",
        "unknown age"
    )

    diagnosis = patient.get(
        "diagnosis",
        "no diagnosis recorded"
    )

    body = (
        f"{name}\n\n"
        f"{age}-year-old patient with "
        f"{diagnosis}.\n\n"
        f"NEWS2: "
        f"{news2 if news2 is not None else 'not recorded'}\n"
        f"AI deterioration index: "
        f"{deterioration}%\n"
        f"Risk category: {risk}\n\n"
        f"Current observations:\n"
        f"{_vitals_line(current)}\n\n"
        f"Key factors:\n"
    )

    if reasons:
        body += "\n".join(
            f"• {reason}"
            for reason in reasons
        )
    else:
        body += (
            "• No major deterioration factors "
            "are currently recorded."
        )

    return body


# ============================================================
# VITAL-SPECIFIC QUESTIONS
# ============================================================

def _vital_question(patient, question):
    """Answer questions about individual vital signs."""

    vitals = patient.get(
        "latest_vitals"
    ) or {}

    q = question.lower()

    # --------------------------------------------------------
    # SpO2
    # --------------------------------------------------------

    if (
        "spo2" in q
        or "sp02" in q
        or "oxygen saturation" in q
        or "oxygen level" in q
        or "oxygen" in q
    ):

        value = vitals.get(
            "spo2",
            "not recorded"
        )

        oxygen = vitals.get(
            "on_oxygen"
        )

        oxygen_status = (
            "The patient is recorded as receiving supplemental oxygen."
            if oxygen is True
            else
            "The patient is recorded as being on room air."
            if oxygen is False
            else
            "Oxygen support status is not recorded."
        )

        return (
            f"SpO2 is currently {value}%.\n\n"
            f"{oxygen_status}\n\n"
            f"Recorded SpO2 should be interpreted together "
            f"with the patient's overall clinical condition."
        )

    # --------------------------------------------------------
    # HEART RATE
    # --------------------------------------------------------

    if (
        "heart rate" in q
        or "pulse" in q
        or "hr" in q
        or "heartbeat" in q
    ):

        value = vitals.get(
            "pulse",
            "not recorded"
        )

        return (
            f"Current heart rate is {value} bpm.\n\n"
            f"Review this together with the patient's "
            f"other observations and trend."
        )

    # --------------------------------------------------------
    # RESPIRATORY RATE
    # --------------------------------------------------------

    if (
        "respiratory rate" in q
        or "respiration rate" in q
        or "breathing rate" in q
        or "rr" in q
        or "respiration" in q
    ):

        value = vitals.get(
            "respiration_rate",
            "not recorded"
        )

        return (
            f"Current respiratory rate is "
            f"{value}/min.\n\n"
            f"An elevated respiratory rate can be an "
            f"important deterioration signal and should "
            f"be interpreted with the rest of the clinical picture."
        )

    # --------------------------------------------------------
    # BLOOD PRESSURE
    # --------------------------------------------------------

    if (
        "blood pressure" in q
        or "bp" in q
        or "systolic" in q
        or "diastolic" in q
    ):

        systolic = vitals.get(
            "systolic_bp",
            "not recorded"
        )

        diastolic = vitals.get(
            "diastolic_bp",
            "not recorded"
        )

        return (
            f"Current blood pressure is "
            f"{systolic}/{diastolic} mmHg.\n\n"
            f"Review the blood pressure alongside "
            f"heart rate, perfusion indicators and the "
            f"overall clinical condition."
        )

    # --------------------------------------------------------
    # TEMPERATURE
    # --------------------------------------------------------

    if (
        "temperature" in q
        or "temp" in q
        or "fever" in q
    ):

        value = vitals.get(
            "temperature",
            "not recorded"
        )

        return (
            f"Current temperature is {value} C.\n\n"
            f"Temperature trends can provide useful "
            f"context when interpreted with the other "
            f"recorded observations."
        )

    # --------------------------------------------------------
    # BLOOD SUGAR
    # --------------------------------------------------------

    if (
        "blood sugar" in q
        or "glucose" in q
        or "sugar" in q
    ):

        value = vitals.get(
            "blood_sugar",
            "not recorded"
        )

        return (
            f"Recorded blood sugar is {value}.\n\n"
            f"Interpret the value according to the "
            f"patient's clinical context and monitoring plan."
        )

    # --------------------------------------------------------
    # URINE OUTPUT
    # --------------------------------------------------------

    if (
        "urine" in q
        or "urine output" in q
    ):

        value = vitals.get(
            "urine_output",
            "not recorded"
        )

        return (
            f"Recorded urine output is {value}.\n\n"
            f"Review urine output as part of the broader "
            f"fluid balance and clinical assessment."
        )

    return None


# ============================================================
# RISK QUESTIONS
# ============================================================

def _risk_answer(patient):
    """Explain current risk factors."""

    vitals = patient.get(
        "latest_vitals"
    ) or {}

    risk = patient.get(
        "risk_band",
        "LOW"
    )

    news2 = patient.get(
        "news2_total"
    )

    deterioration = patient.get(
        "deterioration_index",
        "not available"
    )

    reasons = _drivers(
        patient,
        vitals
    )

    body = (
        f"Current risk category: {risk}\n\n"
        f"NEWS2: "
        f"{news2 if news2 is not None else 'not recorded'}\n"
        f"AI deterioration index: "
        f"{deterioration}%\n\n"
        f"Recorded factors contributing to concern:\n"
    )

    if reasons:
        body += "\n".join(
            f"• {reason}"
            for reason in reasons
        )
    else:
        body += (
            "• No major deterioration drivers "
            "are currently recorded."
        )

    body += (
        "\n\nThis is a demo risk assessment based only "
        "on the application's recorded observations. "
        "It does not replace clinical assessment."
    )

    return body


# ============================================================
# CHANGES
# ============================================================

def _changes_answer(history):
    """Explain changes between observations."""

    if len(history) < 2:
        return (
            "There are not enough historical observations "
            "to compare the patient's trend."
        )

    previous = history[-2].get(
        "payload"
    ) or {}

    current = history[-1].get(
        "payload"
    ) or {}

    lines = _change_lines(
        previous,
        current
    )

    return (
        "Changes since the previous recorded observation:\n\n"
        + "\n".join(
            f"• {line}"
            for line in lines
        )
    )


# ============================================================
# REVIEW
# ============================================================

def _review_answer(patient):
    """Generate monitoring-oriented review suggestions."""

    vitals = patient.get(
        "latest_vitals"
    ) or {}

    reasons = _drivers(
        patient,
        vitals
    )

    body = (
        "Suggested clinical review areas:\n\n"
        "• Review the latest vital signs.\n"
        "• Review respiratory status and oxygen requirement.\n"
        "• Reassess heart rate and blood pressure.\n"
        "• Review temperature and recent trend.\n"
        "• Review the latest NEWS2 value and trend.\n"
    )

    if reasons:
        body += (
            "\nCurrent recorded factors to pay particular "
            "attention to:\n\n"
            + "\n".join(
                f"• {reason}"
                for reason in reasons
            )
        )

    body += (
        "\n\nThese are monitoring suggestions for the "
        "demo and are not diagnosis or treatment instructions."
    )

    return body


# ============================================================
# NEWS2
# ============================================================

def _news2_answer(patient):
    """Explain NEWS2."""

    score = patient.get(
        "news2_total"
    )

    risk = patient.get(
        "risk_band",
        "LOW"
    )

    vitals = patient.get(
        "latest_vitals"
    ) or {}

    return (
        f"Current NEWS2 score: "
        f"{score if score is not None else 'not recorded'}\n\n"
        f"Current application risk category: {risk}\n\n"
        f"Recorded observations:\n"
        f"{_vitals_line(vitals)}\n\n"
        f"NEWS2 summarizes physiological observations. "
        f"It should be interpreted together with the patient's "
        f"clinical condition and local clinical protocols."
    )


# ============================================================
# SBAR
# ============================================================

def _sbar_answer(patient):
    """Generate an SBAR communication draft."""

    current = patient.get(
        "latest_vitals"
    ) or {}

    score = patient.get(
        "news2_total"
    )

    name = patient.get(
        "name",
        "Patient"
    )

    bed = patient.get(
        "bed",
        "Unknown bed"
    )

    diagnosis = patient.get(
        "diagnosis",
        "No diagnosis recorded"
    )

    reasons = _drivers(
        patient,
        current
    )

    if reasons:
        assessment = (
            "Recorded concern factors: "
            + ", ".join(reasons)
            + "."
        )
    else:
        assessment = (
            "No major deterioration drivers are "
            "currently recorded."
        )

    return (
        "SITUATION\n"
        f"{name} in {bed} has a current NEWS2 of "
        f"{score if score is not None else 'not recorded'} "
        f"and requires review of the latest observations.\n\n"

        "BACKGROUND\n"
        f"{diagnosis}.\n\n"

        "ASSESSMENT\n"
        f"{_vitals_line(current)}.\n"
        f"{assessment}\n\n"

        "RECOMMENDATION\n"
        "Review the current observations, recent trend, "
        "and monitoring plan. Escalate according to the "
        "appropriate clinical protocol if indicated."
    )


# ============================================================
# UNIT LEVEL QUESTIONS
# ============================================================

def _unit_answer(patients, question):
    """Answer questions about the ICU patient list."""

    if not patients:
        return (
            "No patients are currently available "
            "for unit-level review."
        )

    q = question.lower()

    # --------------------------------------------------------
    # HIGH RISK PATIENTS
    # --------------------------------------------------------

    high_risk = [
        patient
        for patient in patients
        if patient.get("risk_band") == "HIGH"
    ]

    # --------------------------------------------------------
    # ALERTS
    # --------------------------------------------------------

    alert_patients = [
        patient
        for patient in patients
        if patient.get("active_alert")
    ]

    # --------------------------------------------------------
    # WHO NEEDS ATTENTION
    # --------------------------------------------------------

    if (
        "who" in q
        or "patient" in q
        or "attention" in q
        or "risk" in q
        or "critical" in q
        or "unstable" in q
    ):

        ranked = sorted(
            patients,
            key=lambda patient: (
                patient.get("risk_band") == "HIGH",
                bool(patient.get("active_alert")),
                patient.get("news2_total") or 0,
                patient.get("deterioration_index") or 0,
            ),
            reverse=True
        )

        lines = []

        for index, patient in enumerate(
            ranked[:5],
            1
        ):
            lines.append(
                f"{index}. "
                f"{patient.get('bed', 'Unknown bed')} - "
                f"{patient.get('name', 'Unknown patient')} | "
                f"NEWS2 "
                f"{patient.get('news2_total', 'N/A')} | "
                f"AI risk "
                f"{patient.get('deterioration_index', 'N/A')}% | "
                f"{patient.get('risk_band', 'LOW')}"
            )

        return (
            "Patients requiring attention:\n\n"
            + "\n".join(lines)
            + "\n\n"
            f"High-risk patients: {len(high_risk)}\n"
            f"Patients with active alerts: "
            f"{len(alert_patients)}"
        )

    # --------------------------------------------------------
    # ALERT QUESTION
    # --------------------------------------------------------

    if (
        "alert" in q
        or "alarm" in q
    ):

        if not alert_patients:
            return (
                "There are currently no active alerts "
                "recorded in the unit."
            )

        lines = []

        for patient in alert_patients:
            alert = patient.get(
                "active_alert"
            ) or {}

            lines.append(
                f"• {patient.get('bed')} - "
                f"{patient.get('name')}: "
                f"{alert.get('reason', 'Active alert')}"
            )

        return (
            "Active unit alerts:\n\n"
            + "\n".join(lines)
        )

    # --------------------------------------------------------
    # UNIT SUMMARY
    # --------------------------------------------------------

    return (
        f"Unit overview:\n\n"
        f"Total patients: {len(patients)}\n"
        f"High-risk patients: {len(high_risk)}\n"
        f"Patients with active alerts: "
        f"{len(alert_patients)}\n\n"
        "Use questions such as:\n"
        "• Who needs attention?\n"
        "• Which patients have alerts?\n"
        "• Which patient has the highest risk?"
    )


# ============================================================
# FREE TEXT QUESTION
# ============================================================

def _free_question(patient, history, question):
    """
    Understand the user's free-text question.

    This function is the key fix for the original problem.
    """

    if not question:
        return (
            "Please ask a question about the selected patient.\n\n"
            "Examples:\n"
            "• What is the patient's SpO2?\n"
            "• What is the heart rate?\n"
            "• What changed?\n"
            "• Why is this patient high risk?\n"
            "• What is the NEWS2 score?\n"
            "• Give me an SBAR."
        )

    q = question.lower().strip()

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    if (
        q in {"summary", "summarize", "overview"}
        or "give me a summary" in q
        or "patient summary" in q
        or "patient overview" in q
    ):
        return _summary(patient)

    # --------------------------------------------------------
    # VITALS
    # --------------------------------------------------------

    vital_answer = _vital_question(
        patient,
        question
    )

    if vital_answer:
        return vital_answer

    # --------------------------------------------------------
    # RISK
    # --------------------------------------------------------

    if (
        "why" in q
        or "risk" in q
        or "deteriorat" in q
        or "concern" in q
        or "unstable" in q
        or "danger" in q
    ):
        return _risk_answer(patient)

    # --------------------------------------------------------
    # CHANGES / TREND
    # --------------------------------------------------------

    if (
        "change" in q
        or "trend" in q
        or "previous" in q
        or "before" in q
        or "improved" in q
        or "worsened" in q
        or "deteriorated" in q
    ):
        return _changes_answer(history)

    # --------------------------------------------------------
    # NEWS2
    # --------------------------------------------------------

    if (
        "news2" in q
        or "news 2" in q
        or "score" in q
    ):
        return _news2_answer(patient)

    # --------------------------------------------------------
    # REVIEW
    # --------------------------------------------------------

    if (
        "review" in q
        or "check" in q
        or "monitor" in q
        or "look at" in q
    ):
        return _review_answer(patient)

    # --------------------------------------------------------
    # SBAR
    # --------------------------------------------------------

    if (
        "sbar" in q
        or "handoff" in q
        or "handover" in q
        or "communicate" in q
    ):
        return _sbar_answer(patient)

    # --------------------------------------------------------
    # DIAGNOSIS
    # --------------------------------------------------------

    if (
        "diagnosis" in q
        or "diagnosed" in q
        or "condition" in q
    ):
        return (
            f"Recorded diagnosis/condition:\n\n"
            f"{patient.get('diagnosis', 'No diagnosis recorded')}."
        )

    # --------------------------------------------------------
    # AGE
    # --------------------------------------------------------

    if (
        "how old" in q
        or "age" in q
    ):
        return (
            f"{patient.get('name', 'The patient')} "
            f"is {patient.get('age', 'an unknown age')} "
            f"years old."
        )

    # --------------------------------------------------------
    # BED
    # --------------------------------------------------------

    if (
        "which bed" in q
        or "bed number" in q
        or "where is" in q
    ):
        return (
            f"{patient.get('name', 'The patient')} "
            f"is assigned to "
            f"{patient.get('bed', 'an unrecorded bed')}."
        )

    # --------------------------------------------------------
    # MEDICAL HISTORY
    # --------------------------------------------------------

    if (
        "history" in q
        or "medical history" in q
    ):
        return (
            f"Recorded medical history:\n\n"
            f"{patient.get('medical_history', 'No additional history recorded.')}"
        )

    # --------------------------------------------------------
    # OXYGEN
    # --------------------------------------------------------

    if (
        "oxygen support" in q
        or "oxygen therapy" in q
        or "on oxygen" in q
    ):
        oxygen = (
            patient.get("latest_vitals") or {}
        ).get("on_oxygen")

        if oxygen is True:
            status = "The patient is recorded as being on supplemental oxygen."
        elif oxygen is False:
            status = "The patient is recorded as being on room air."
        else:
            status = "Oxygen support status is not recorded."

        return status

    # --------------------------------------------------------
    # FALLBACK
    # --------------------------------------------------------

    return (
        f"I can answer questions using the recorded data "
        f"for {patient.get('name', 'this patient')}.\n\n"

        f"Current observations:\n"
        f"{_vitals_line(patient.get('latest_vitals') or {})}\n\n"

        "Try asking something specific, for example:\n"
        "• What is the patient's SpO2?\n"
        "• What is the heart rate?\n"
        "• What is the blood pressure?\n"
        "• What changed?\n"
        "• Why is this patient high risk?\n"
        "• What is the NEWS2 score?\n"
        "• What should I review?\n"
        "• Give me an SBAR."
    )


# ============================================================
# MAIN COPILOT FUNCTION
# ============================================================

def answer(
    patient,
    history,
    patients=None,
    action="summary",
    question=""
):
    """
    Main Clinical Copilot entry point.

    Parameters:
        patient   -> selected patient dictionary
        history   -> patient's historical observations
        patients  -> complete patient list for unit questions
        action    -> quick action
        question  -> actual user-entered question

    Returns:
        Dictionary suitable for Flask jsonify().
    """

    # --------------------------------------------------------
    # UNIT LEVEL
    # --------------------------------------------------------

    if action == "unit":

        body = _unit_answer(
            patients or [],
            question
        )

        return {
            "title": "Sentinel Clinical Copilot",
            "body": body,
            "risk": "UNIT REVIEW",
            "patient": None,
            "sbar": None,
        }

    # --------------------------------------------------------
    # NO PATIENT
    # --------------------------------------------------------

    if not patient:

        if patients:

            body = _unit_answer(
                patients,
                question
            )

            return {
                "title": "Sentinel Clinical Copilot",
                "body": body,
                "risk": "UNIT REVIEW",
                "patient": None,
                "sbar": None,
            }

        return {
            "title": "Sentinel Clinical Copilot",
            "body": (
                "Select a patient before asking "
                "a patient-specific question."
            ),
            "risk": None,
            "patient": None,
            "sbar": None,
        }

    # --------------------------------------------------------
    # QUICK ACTIONS
    # --------------------------------------------------------

    if action == "summary":

        body = _summary(patient)

    elif action == "why":

        body = _risk_answer(patient)

    elif action == "changes":

        body = _changes_answer(history)

    elif action == "review":

        body = _review_answer(patient)

    elif action == "news2":

        body = _news2_answer(patient)

    elif action == "sbar":

        body = _sbar_answer(patient)

    # --------------------------------------------------------
    # FREE TEXT QUESTION
    # --------------------------------------------------------

    elif action == "question":

        body = _free_question(
            patient,
            history,
            question
        )

    # --------------------------------------------------------
    # UNKNOWN ACTION
    # --------------------------------------------------------

    else:

        body = _free_question(
            patient,
            history,
            question
        )

    # --------------------------------------------------------
    # RESPONSE
    # --------------------------------------------------------

    risk = patient.get(
        "risk_band",
        "LOW"
    )

    return {
        "title": "Sentinel Clinical Copilot",
        "body": body,
        "risk": risk,
        "patient": patient.get("name"),
        "sbar": body if action == "sbar" else None,
    }