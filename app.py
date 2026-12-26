import json
import os
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from news2 import score_vitals
from clinical_copilot_service import answer as copilot_answer


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "icu_monitor.db")
ALERT_THRESHOLD = 5
DEMO_USERS = {
    "nurse": {"username": "nurse", "password": "nurse123", "label": "R. Chen"},
    "doctor": {"username": "doctor", "password": "doctor123", "label": "Dr. Patel"},
    "admin": {"username": "admin", "password": "admin123", "label": "ICU Administrator"},
}

app = Flask(__name__, template_folder=BASE_DIR, static_folder=BASE_DIR, static_url_path="")
app.config["SECRET_KEY"] = os.environ.get("SENTINEL_SECRET_KEY", "sentinel-demo-session-key")


def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                if request.path.startswith("/api/"):
                    return jsonify(error="Authentication required."), 401
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, bed TEXT NOT NULL,
            mrn TEXT NOT NULL, age INTEGER NOT NULL, diagnosis TEXT NOT NULL,
            assigned_nurse TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS vitals (
            id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL,
            recorded_at TEXT NOT NULL, payload TEXT NOT NULL, news2_total INTEGER NOT NULL,
            FOREIGN KEY(patient_id) REFERENCES patients(id)
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id INTEGER NOT NULL,
            created_at TEXT NOT NULL, reason TEXT NOT NULL, acknowledged INTEGER DEFAULT 0,
            FOREIGN KEY(patient_id) REFERENCES patients(id)
        );
        CREATE TABLE IF NOT EXISTS handoffs (
            patient_id INTEGER PRIMARY KEY, situation TEXT NOT NULL, background TEXT NOT NULL,
            assessment TEXT NOT NULL, recommendation TEXT NOT NULL, updated_at TEXT NOT NULL,
            FOREIGN KEY(patient_id) REFERENCES patients(id)
        );
        CREATE TABLE IF NOT EXISTS monitoring_plans (
            patient_id INTEGER PRIMARY KEY, vital_parameters TEXT NOT NULL,
            frequency_minutes INTEGER NOT NULL DEFAULT 60, alert_hr_high INTEGER NOT NULL DEFAULT 120,
            alert_hr_low INTEGER NOT NULL DEFAULT 50, alert_spo2_low INTEGER NOT NULL DEFAULT 92,
            consultant TEXT NOT NULL DEFAULT 'Dr. Patel', updated_at TEXT NOT NULL,
            FOREIGN KEY(patient_id) REFERENCES patients(id)
        );
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL,
            patient_id INTEGER, actor TEXT NOT NULL, created_at TEXT NOT NULL
        );
    """)
    patient_columns = {row["name"] for row in db.execute("PRAGMA table_info(patients)").fetchall()}
    if "access_code" not in patient_columns:
        db.execute("ALTER TABLE patients ADD COLUMN access_code TEXT")
    if "medical_history" not in patient_columns:
        db.execute("ALTER TABLE patients ADD COLUMN medical_history TEXT")
    seeded = db.execute("SELECT value FROM app_meta WHERE key = 'demo_seeded'").fetchone()
    if not seeded and db.execute("SELECT COUNT(*) FROM patients").fetchone()[0] == 0:
        patients = [
            (1, "Maya Thompson", "ICU-01", "MRN-20481", 54, "Septic shock · day 2", "R. Chen"),
            (2, "Daniel Okafor", "ICU-03", "MRN-20496", 68, "Post-op respiratory failure", "R. Chen"),
            (3, "Evelyn Hart", "ICU-07", "MRN-20512", 77, "Acute decompensated heart failure", "R. Chen"),
            (4, "Luis Martinez", "ICU-09", "MRN-20528", 42, "DKA · insulin infusion", "R. Chen"),
        ]
        db.executemany("INSERT INTO patients(id, name, bed, mrn, age, diagnosis, assigned_nurse) VALUES (?, ?, ?, ?, ?, ?, ?)", patients)
        seed_vitals = [
            (1, {"respiration_rate": 28, "spo2": 89, "on_oxygen": True, "systolic_bp": 94, "diastolic_bp": 60, "pulse": 118, "consciousness": "ALERT", "temperature": 39.2, "blood_sugar": 164, "urine_output": 22}),
            (2, {"respiration_rate": 22, "spo2": 94, "on_oxygen": True, "systolic_bp": 112, "diastolic_bp": 68, "pulse": 102, "consciousness": "ALERT", "temperature": 37.4, "blood_sugar": 118, "urine_output": 42}),
            (3, {"respiration_rate": 20, "spo2": 95, "on_oxygen": False, "systolic_bp": 106, "diastolic_bp": 64, "pulse": 96, "consciousness": "ALERT", "temperature": 36.8, "blood_sugar": 106, "urine_output": 36}),
            (4, {"respiration_rate": 17, "spo2": 98, "on_oxygen": False, "systolic_bp": 124, "diastolic_bp": 78, "pulse": 88, "consciousness": "ALERT", "temperature": 37.0, "blood_sugar": 132, "urine_output": 58}),
        ]
        now = datetime.now(timezone.utc).isoformat()
        for patient_id, payload in seed_vitals:
            result = score_vitals(payload)
            db.execute("INSERT INTO vitals(patient_id, recorded_at, payload, news2_total) VALUES (?, ?, ?, ?)", (patient_id, now, json.dumps(payload), result["total"]))
    db.execute("INSERT OR IGNORE INTO app_meta(key, value) VALUES ('demo_seeded', 'true')")
    for patient in db.execute("SELECT id FROM patients WHERE access_code IS NULL OR access_code = ''").fetchall():
        db.execute("UPDATE patients SET access_code = ? WHERE id = ?", (f"SENTINEL-{patient['id']:02d}", patient["id"]))
    db.execute("UPDATE patients SET medical_history = diagnosis || '. Current ICU episode.' WHERE medical_history IS NULL OR medical_history = ''")
    db.commit()
    db.close()


def mock_deterioration_index(patient_id, news2_total, vitals):
    """Deterministic demo heuristic; replace with a validated model in production."""
    score = news2_total * 8
    score += max(0, 96 - float(vitals.get("spo2", 96))) * 1.7
    score += max(0, float(vitals.get("pulse", 80)) - 90) * 0.35
    score += max(0, float(vitals.get("respiration_rate", 16)) - 20) * 1.5
    score += (patient_id * 3) % 7
    return min(98, max(4, round(score)))


def patient_payload(row):
    db = get_db()
    vital = db.execute("SELECT * FROM vitals WHERE patient_id = ? ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()
    handoff = db.execute("SELECT * FROM handoffs WHERE patient_id = ?", (row["id"],)).fetchone()
    plan = db.execute("SELECT * FROM monitoring_plans WHERE patient_id = ?", (row["id"],)).fetchone()
    active_alert = db.execute("SELECT id, reason, created_at FROM alerts WHERE patient_id = ? AND acknowledged = 0 ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()
    db.close()
    if not vital:
        return {**dict(row), "latest_vitals": None, "news2_total": None, "active_alert": dict(active_alert) if active_alert else None, "handoff": dict(handoff) if handoff else None, "monitoring_plan": dict(plan) if plan else None, "deterioration_index": 0, "deterioration_label": "Awaiting vitals", "risk_band": "LOW"}
    vitals = json.loads(vital["payload"])
    index = mock_deterioration_index(row["id"], vital["news2_total"], vitals)
    band = "HIGH" if vital["news2_total"] >= 7 or index >= 70 else "MEDIUM" if vital["news2_total"] >= 5 or index >= 40 else "LOW"
    drivers = []
    if vitals.get("spo2", 100) < 94:
        drivers.append("declining SpO₂")
    if vitals.get("pulse", 0) > 110:
        drivers.append("rising heart rate")
    if vitals.get("respiration_rate", 0) > 20:
        drivers.append("increased respiratory rate")
    return {**dict(row), "latest_vitals": vitals, "news2_total": vital["news2_total"], "active_alert": dict(active_alert) if active_alert else None, "handoff": dict(handoff) if handoff else None, "monitoring_plan": dict(plan) if plan else None, "deterioration_index": index, "deterioration_label": "High concern" if band == "HIGH" else "Watch closely" if band == "MEDIUM" else "Stable trajectory", "risk_band": band, "risk_drivers": drivers or ["no major trend drivers"], "recorded_at": vital["recorded_at"]}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        payload = request.get_json(silent=True) if request.is_json else request.form
        role = str(payload.get("role", "")).lower()
        user = DEMO_USERS.get(role)
        if user and payload.get("username") == user["username"] and payload.get("password") == user["password"]:
            session.clear()
            session["role"] = role
            session["actor"] = user["label"]
            destination = request.args.get("next") or {"nurse": "nurse_dashboard", "doctor": "doctor_dashboard", "admin": "admin_dashboard"}[role]
            return jsonify(ok=True, redirect=url_for(destination)) if request.is_json else redirect(destination)
        if request.is_json:
            return jsonify(error="Role, username, or password is incorrect."), 401
        return render_template("login.html", error="Role, username, or password is incorrect.")
    return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/nurse")
@role_required("nurse", "admin")
def nurse_dashboard():
    db = get_db()
    patients = db.execute("SELECT * FROM patients WHERE assigned_nurse = ?", ("R. Chen",)).fetchall()
    db.close()
    return render_template("nurse_dashboard.html", patients=patients, nurse_name="R. Chen")


@app.route("/doctor")
@role_required("doctor", "admin")
def doctor_dashboard():
    return render_template("doctor_dashboard.html")


@app.route("/workflow")
@role_required("doctor", "admin")
def workflow_dashboard():
    return render_template("workflow.html")


@app.route("/patient")
def patient_dashboard():
    return render_template("patient_dashboard.html")


@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    return render_template("admin_dashboard.html")


@app.get("/family/<int:patient_id>")
def family_portal(patient_id):
    db = get_db()
    patient = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    db.close()
    if not patient:
        return "Patient not found", 404
    return render_template("family_portal.html", patient=patient_payload(patient))


@app.get("/api/patients")
@role_required("nurse", "doctor", "admin")
def patients_api():
    db = get_db()
    if session.get("patient_id"):
        rows = db.execute("SELECT * FROM patients WHERE id = ?", (session["patient_id"],)).fetchall()
    else:
        rows = db.execute("SELECT * FROM patients ORDER BY bed").fetchall()
    db.close()
    return jsonify([patient_payload(row) for row in rows])


@app.post("/api/copilot")
@role_required("nurse", "doctor", "admin")
def copilot_api():
    payload = request.get_json(silent=True) or {}
    patient_id = payload.get("patient_id")
    action = str(payload.get("action", "summary"))
    db = get_db()
    if patient_id:
        row = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if not row:
            db.close()
            return jsonify(error="Patient not found."), 404
        history_rows = db.execute("SELECT recorded_at, payload, news2_total FROM vitals WHERE patient_id = ? ORDER BY id ASC", (patient_id,)).fetchall()
        patient = patient_payload(row)
        history = [{**dict(item), "payload": json.loads(item["payload"])} for item in history_rows]
        db.close()
        return jsonify(copilot_answer(patient, history, action=action))
    rows = db.execute("SELECT * FROM patients ORDER BY bed").fetchall()
    db.close()
    return jsonify(copilot_answer(None, [], patients=[patient_payload(row) for row in rows], action=action))


@app.post("/api/patient/login")
def patient_login():
    payload = request.get_json(silent=True) or {}
    bed = str(payload.get("bed", "")).strip().upper()
    patient_name = str(payload.get("name", "")).strip().casefold()
    db = get_db()
    patient = db.execute("SELECT id FROM patients WHERE UPPER(bed) = ? AND lower(name) = ?", (bed, patient_name)).fetchone()
    db.close()
    if not patient:
        return jsonify(error="Bed or access code is incorrect."), 401
    session["patient_id"] = patient["id"]
    return jsonify(ok=True)


@app.post("/api/patient/logout")
def patient_logout():
    session.pop("patient_id", None)
    return jsonify(ok=True)


@app.get("/api/patient/me")
def patient_me():
    patient_id = session.get("patient_id")
    if not patient_id:
        return jsonify(error="Patient login required."), 401
    db = get_db()
    patient = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    db.close()
    if not patient:
        session.pop("patient_id", None)
        return jsonify(error="Patient record unavailable."), 401
    record = patient_payload(patient)
    # The patient portal receives status-only information, never unit-wide data or raw vitals.
    return jsonify({"id": record["id"], "name": record["name"], "bed": record["bed"], "age": record["age"], "diagnosis": record["diagnosis"], "medical_history": record.get("medical_history"), "assigned_nurse": record["assigned_nurse"], "risk_band": record["risk_band"], "recorded_at": record.get("recorded_at")})


@app.get("/api/admin/summary")
@role_required("admin")
def admin_summary():
    db = get_db()
    patients = db.execute("SELECT * FROM patients ORDER BY bed").fetchall()
    audit = db.execute("SELECT id, action, patient_id, actor, created_at FROM audit_logs ORDER BY id DESC LIMIT 20").fetchall()
    db.close()
    records = [patient_payload(row) for row in patients]
    return jsonify({"patients": records, "audit": [dict(row) for row in audit], "open_alerts": sum(1 for patient in records if patient.get("active_alert")), "database": {"patients": len(records), "observations": sum(1 for patient in records if patient.get("latest_vitals"))}})


@app.post("/api/patients")
@role_required("nurse", "admin")
def add_patient():
    payload = request.get_json(silent=True) or {}
    required = ("name", "bed", "mrn", "age", "diagnosis")
    if any(not str(payload.get(key, "")).strip() for key in required):
        return jsonify(error="Name, bed, MRN, age, and diagnosis are required."), 400
    try:
        age = int(payload["age"])
        if age < 0 or age > 120:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(error="Age must be between 0 and 120."), 400
    db = get_db()
    if db.execute("SELECT id FROM patients WHERE bed = ? OR mrn = ?", (payload["bed"].strip(), payload["mrn"].strip())).fetchone():
        db.close()
        return jsonify(error="That bed or MRN is already in use."), 409
    cursor = db.execute("INSERT INTO patients(name, bed, mrn, age, diagnosis, assigned_nurse, medical_history) VALUES (?, ?, ?, ?, ?, ?, ?)", (payload["name"].strip(), payload["bed"].strip().upper(), payload["mrn"].strip().upper(), age, payload["diagnosis"].strip(), payload.get("assigned_nurse", "R. Chen").strip() or "R. Chen", payload.get("medical_history", "No additional history recorded.").strip() or "No additional history recorded."))
    db.execute("UPDATE patients SET access_code = ? WHERE id = ?", (f"SENTINEL-{cursor.lastrowid:02d}", cursor.lastrowid))
    db.commit()
    patient = db.execute("SELECT * FROM patients WHERE id = ?", (cursor.lastrowid,)).fetchone()
    db.close()
    return jsonify(patient_payload(patient)), 201


@app.post("/api/patients/<int:patient_id>/plan")
@role_required("doctor", "admin")
def save_monitoring_plan(patient_id):
    payload = request.get_json(silent=True) or {}
    try:
        frequency = int(payload.get("frequency_minutes", 60))
        if frequency < 15 or frequency > 1440:
            raise ValueError
        thresholds = {key: int(payload.get(key, default)) for key, default in (("alert_hr_high", 120), ("alert_hr_low", 50), ("alert_spo2_low", 92))}
    except (TypeError, ValueError):
        return jsonify(error="Frequency and alert thresholds must be valid numbers."), 400
    db = get_db()
    if not db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
        db.close()
        return jsonify(error="Patient not found."), 404
    now = datetime.now(timezone.utc).isoformat()
    db.execute("INSERT INTO monitoring_plans(patient_id, vital_parameters, frequency_minutes, alert_hr_high, alert_hr_low, alert_spo2_low, consultant, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(patient_id) DO UPDATE SET vital_parameters=excluded.vital_parameters, frequency_minutes=excluded.frequency_minutes, alert_hr_high=excluded.alert_hr_high, alert_hr_low=excluded.alert_hr_low, alert_spo2_low=excluded.alert_spo2_low, consultant=excluded.consultant, updated_at=excluded.updated_at", (patient_id, payload.get("vital_parameters", "HR, BP, temperature, RR, SpO₂, blood sugar, urine output"), frequency, thresholds["alert_hr_high"], thresholds["alert_hr_low"], thresholds["alert_spo2_low"], payload.get("consultant", "Dr. Patel"), now))
    db.execute("INSERT INTO audit_logs(action, patient_id, actor, created_at) VALUES (?, ?, ?, ?)", ("Monitoring plan updated", patient_id, payload.get("consultant", "Dr. Patel"), now))
    db.commit()
    db.close()
    return jsonify(ok=True, monitoring_plan={"frequency_minutes": frequency, **thresholds, "updated_at": now})


@app.get("/api/reports/daily")
@role_required("nurse", "doctor", "admin")
def daily_report():
    db = get_db()
    rows = db.execute("SELECT patients.name, patients.bed, vitals.recorded_at, vitals.payload, vitals.news2_total FROM vitals JOIN patients ON patients.id = vitals.patient_id ORDER BY vitals.recorded_at DESC LIMIT 100").fetchall()
    db.close()
    return jsonify([{**dict(row), "payload": json.loads(row["payload"]), "sign_off": "R. Chen"} for row in rows])


@app.delete("/api/patients/<int:patient_id>")
@role_required("nurse", "admin")
def delete_patient(patient_id):
    db = get_db()
    patient = db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not patient:
        db.close()
        return jsonify(error="Patient not found."), 404
    # Delete the dependent clinical records in the same transaction as the patient.
    db.execute("DELETE FROM vitals WHERE patient_id = ?", (patient_id,))
    db.execute("DELETE FROM alerts WHERE patient_id = ?", (patient_id,))
    db.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
    db.commit()
    db.close()
    return jsonify(ok=True, deleted_id=patient_id)


@app.get("/api/patients/<int:patient_id>/vitals")
@role_required("nurse", "doctor", "admin")
def patient_vitals_history(patient_id):
    if session.get("patient_id") and session["patient_id"] != patient_id:
        return jsonify(error="Access denied."), 403
    db = get_db()
    rows = db.execute("SELECT recorded_at, payload, news2_total FROM vitals WHERE patient_id = ? ORDER BY id DESC LIMIT 12", (patient_id,)).fetchall()
    db.close()
    return jsonify([{**dict(row), "payload": json.loads(row["payload"])} for row in reversed(rows)])


@app.post("/api/patients/<int:patient_id>/handoff")
@role_required("nurse", "doctor", "admin")
def save_handoff(patient_id):
    payload = request.get_json(silent=True) or {}
    fields = ("situation", "background", "assessment", "recommendation")
    if any(not str(payload.get(field, "")).strip() for field in fields):
        return jsonify(error="Complete all SBAR fields before saving."), 400
    db = get_db()
    if not db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
        db.close()
        return jsonify(error="Patient not found."), 404
    now = datetime.now(timezone.utc).isoformat()
    db.execute("INSERT INTO handoffs(patient_id, situation, background, assessment, recommendation, updated_at) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(patient_id) DO UPDATE SET situation=excluded.situation, background=excluded.background, assessment=excluded.assessment, recommendation=excluded.recommendation, updated_at=excluded.updated_at", (patient_id, *(str(payload[field]).strip() for field in fields), now))
    db.commit()
    db.close()
    return jsonify(ok=True, updated_at=now)


@app.post("/api/patients/<int:patient_id>/vitals")
@role_required("nurse", "admin")
def save_vitals(patient_id):
    payload = request.get_json(silent=True) or {}
    required = ("respiration_rate", "spo2", "systolic_bp", "pulse", "temperature")
    if any(key not in payload for key in required):
        return jsonify(error="All vital fields are required."), 400
    try:
        result = score_vitals(payload)
    except (TypeError, ValueError, KeyError):
        return jsonify(error="Vitals must contain valid numeric values."), 400
    db = get_db()
    if not db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
        db.close()
        return jsonify(error="Patient not found."), 404
    now = datetime.now(timezone.utc).isoformat()
    db.execute("INSERT INTO vitals(patient_id, recorded_at, payload, news2_total) VALUES (?, ?, ?, ?)", (patient_id, now, json.dumps(payload), result["total"]))
    alert = None
    if result["total"] >= ALERT_THRESHOLD:
        patient = db.execute("SELECT name, bed FROM patients WHERE id = ?", (patient_id,)).fetchone()
        reason = f"Combined NEWS2 reached {result['total']} (threshold {ALERT_THRESHOLD})"
        cursor = db.execute("INSERT INTO alerts(patient_id, created_at, reason) VALUES (?, ?, ?)", (patient_id, now, reason))
        alert = {"id": cursor.lastrowid, "reason": reason, "patient_name": patient["name"], "bed": patient["bed"]}
    db.commit()
    db.close()
    return jsonify(news2_total=result["total"], breakdown=result["breakdown"], alert_fired=alert)


@app.get("/api/alerts")
@role_required("nurse", "doctor", "admin")
def alerts_api():
    if session.get("patient_id"):
        return jsonify([])
    db = get_db()
    rows = db.execute("SELECT alerts.*, patients.name patient_name, patients.bed FROM alerts JOIN patients ON patients.id = alerts.patient_id WHERE acknowledged = 0 ORDER BY alerts.id DESC").fetchall()
    db.close()
    return jsonify([dict(row) for row in rows])


@app.post("/api/alerts/<int:alert_id>/ack")
@role_required("nurse", "doctor", "admin")
def acknowledge_alert(alert_id):
    db = get_db()
    db.execute("UPDATE alerts SET acknowledged = 1 WHERE id = ?", (alert_id,))
    db.commit()
    db.close()
    return jsonify(ok=True)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
