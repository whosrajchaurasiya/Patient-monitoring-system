/**
 * calculateNEWS2 — pure client-side NEWS2 (Scale 1) calculator.
 *
 * Runs on every keystroke so the nurse sees the score update live, before
 * saving. This is a UX convenience only: the Flask backend independently
 * recalculates the authoritative score in news2.py on save, so a stale or
 * tampered client value can never be trusted for alerting.
 *
 * @param {Object} v
 * @param {number} v.respiration_rate  breaths/min
 * @param {number} v.spo2              percent
 * @param {boolean} v.on_oxygen
 * @param {number} v.systolic_bp       mmHg
 * @param {number} v.pulse             bpm
 * @param {'ALERT'|'CVPU'} v.consciousness
 * @param {number} v.temperature       degrees C
 * @returns {{ total: number, breakdown: Object, riskBand: 'LOW'|'MEDIUM'|'HIGH' }}
 */
function calculateNEWS2(v) {
  const breakdown = {
    respiration_rate: scoreRespirationRate(v.respiration_rate),
    spo2: scoreSpO2(v.spo2),
    supplemental_oxygen: v.on_oxygen ? 2 : 0,
    systolic_bp: scoreSystolicBP(v.systolic_bp),
    pulse: scorePulse(v.pulse),
    consciousness: v.consciousness === 'ALERT' ? 0 : 3,
    temperature: scoreTemperature(v.temperature),
  };
 
  const total = Object.values(breakdown).reduce((a, b) => a + b, 0);
  const singleRed = Object.values(breakdown).some((s) => s === 3);
 
  let riskBand = 'LOW';
  if (total >= 7) riskBand = 'HIGH';
  else if (total >= 5 || singleRed) riskBand = 'MEDIUM';
 
  return { total, breakdown, riskBand };
}
 
function scoreRespirationRate(rr) {
  if (!isFinite(rr)) return 0;
  if (rr <= 8) return 3;
  if (rr <= 11) return 1;
  if (rr <= 20) return 0;
  if (rr <= 24) return 2;
  return 3;
}
 
function scoreSpO2(spo2) {
  if (!isFinite(spo2)) return 0;
  if (spo2 <= 91) return 3;
  if (spo2 <= 93) return 2;
  if (spo2 <= 95) return 1;
  return 0;
}
 
function scoreSystolicBP(sbp) {
  if (!isFinite(sbp)) return 0;
  if (sbp <= 90) return 3;
  if (sbp <= 100) return 2;
  if (sbp <= 110) return 1;
  if (sbp <= 219) return 0;
  return 3;
}
 
function scorePulse(hr) {
  if (!isFinite(hr)) return 0;
  if (hr <= 40) return 3;
  if (hr <= 50) return 1;
  if (hr <= 90) return 0;
  if (hr <= 110) return 1;
  if (hr <= 130) return 2;
  return 3;
}
 
function scoreTemperature(t) {
  if (!isFinite(t)) return 0;
  if (t <= 35.0) return 3;
  if (t <= 36.0) return 1;
  if (t <= 38.0) return 0;
  if (t <= 39.0) return 1;
  return 2;
}