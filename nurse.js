const ALERT_THRESHOLD = 5; // must match app.py ALERT_THRESHOLD
 
const form = document.getElementById('vitals-form');
const heading = document.getElementById('active-patient-heading');
const sub = document.getElementById('active-patient-sub');
const summaryBox = document.getElementById('news2-summary');
const totalEl = document.getElementById('news2-total');
const bandEl = document.getElementById('news2-band');
const alertNoteEl = document.getElementById('news2-alert-note');
const saveConfirmation = document.getElementById('save-confirmation');
const quickActions = document.getElementById('quick-actions');
const lastObservation = document.getElementById('last-observation');
const deletePatientButton = document.getElementById('delete-patient-btn');
const simulateSepsisButton = document.getElementById('simulate-sepsis-btn');
const familyLinkButton = document.getElementById('family-link-btn');
const sensorToggle = document.getElementById('sensor-toggle');
let sensorTimer = null;
let lastCriticalState = false;
 
let activePatientId = null;
 
// Toggle-button groups (on_oxygen, consciousness) behave like radio buttons
// but read better for stressed users than tiny native radio inputs.
document.querySelectorAll('.toggle-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const name = btn.dataset.name;
    document.querySelectorAll(`.toggle-btn[data-name="${name}"]`).forEach((sibling) => {
      sibling.setAttribute('aria-pressed', sibling === btn ? 'true' : 'false');
      sibling.classList.toggle('bg-clinical-teal', sibling === btn);
      sibling.classList.toggle('text-white', sibling === btn);
      sibling.classList.toggle('border-clinical-teal', sibling === btn);
    });
    recalculate();
  });
});
 
// Any numeric input change re-runs the live NEWS2 preview immediately.
form.querySelectorAll('input[type="number"]').forEach((input) => {
  input.addEventListener('input', recalculate);
});
 
document.querySelectorAll('.patient-item').forEach((item) => {
  item.addEventListener('click', () => selectPatient(item));
});
 
async function selectPatient(item) {
  activePatientId = item.dataset.patientId;
  window.currentPatientId = activePatientId;
  document.dispatchEvent(new CustomEvent('sentinel:patient-selected', { detail: { id: activePatientId } }));
  heading.textContent = `${item.dataset.bed} — ${item.dataset.patientName}`;
  sub.textContent = 'Chart new vitals below. The score updates as you type.';
  form.hidden = false;
  quickActions.hidden = false;
  deletePatientButton.classList.remove('hidden');
  deletePatientButton.classList.add('flex');
  familyLinkButton.classList.remove('hidden');
  familyLinkButton.classList.add('flex');
  saveConfirmation.classList.add('hidden');
 
  document.querySelectorAll('.patient-item').forEach((el) => {
    el.classList.toggle('bg-slate-50', el === item);
    el.classList.toggle('border-clinical-teal', el === item);
    el.setAttribute('aria-current', el === item ? 'true' : 'false');
  });
 
  recalculate();
  await loadLatestVitals();
}

async function loadLatestVitals() {
  const response = await fetch('/api/patients');
  const patients = await response.json();
  const patient = patients.find((entry) => String(entry.id) === String(activePatientId));
  if (!patient || !patient.latest_vitals) {
    lastObservation.textContent = 'No previous observation recorded';
    applyPreset('stable');
    return;
  }
  const vitals = patient.latest_vitals;
  if (patient.handoff) ['situation', 'background', 'assessment', 'recommendation'].forEach((field) => { document.getElementById(`sbar-${field}`).value = patient.handoff[field] || ''; });
  document.getElementById('rr').value = vitals.respiration_rate;
  document.getElementById('spo2').value = vitals.spo2;
  document.getElementById('sbp').value = vitals.systolic_bp;
  document.getElementById('dbp').value = vitals.diastolic_bp || 60;
  document.getElementById('hr').value = vitals.pulse;
  document.getElementById('temp').value = vitals.temperature;
  document.getElementById('blood-sugar').value = vitals.blood_sugar || '';
  document.getElementById('urine-output').value = vitals.urine_output || '';
  document.querySelector(`.toggle-btn[data-name="on_oxygen"][data-value="${vitals.on_oxygen ? '1' : '0'}"]`).click();
  document.querySelector(`.toggle-btn[data-name="consciousness"][data-value="${vitals.consciousness}"]`).click();
  lastObservation.textContent = `Last observation: ${new Date(patient.recorded_at).toLocaleString()}`;
  recalculate();
}

const presets = {
  stable: { rr: 16, spo2: 98, sbp: 122, dbp: 72, hr: 78, temp: 37.0, bloodSugar: 110, urine: 55, oxygen: '0', consciousness: 'ALERT' },
  watch: { rr: 24, spo2: 93, sbp: 102, dbp: 60, hr: 112, temp: 38.4, bloodSugar: 164, urine: 28, oxygen: '1', consciousness: 'ALERT' },
  critical: { rr: 30, spo2: 88, sbp: 88, dbp: 52, hr: 138, temp: 39.4, bloodSugar: 220, urine: 12, oxygen: '1', consciousness: 'CVPU' },
};

function applyPreset(name) {
  const preset = presets[name];
  if (!preset) return;
  Object.entries({ rr: 'rr', spo2: 'spo2', sbp: 'sbp', dbp: 'dbp', hr: 'hr', temp: 'temp', bloodSugar: 'blood-sugar', urine: 'urine-output' }).forEach(([key, id]) => { document.getElementById(id).value = preset[key]; });
  document.querySelector(`.toggle-btn[data-name="on_oxygen"][data-value="${preset.oxygen}"]`).click();
  document.querySelector(`.toggle-btn[data-name="consciousness"][data-value="${preset.consciousness}"]`).click();
  saveConfirmation.classList.add('hidden'); recalculate();
}

function playCriticalChime() {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const context = new (window.AudioContext || window.webkitAudioContext)();
  const oscillator = context.createOscillator(); const gain = context.createGain();
  oscillator.frequency.value = 740; gain.gain.setValueAtTime(0.0001, context.currentTime); gain.gain.exponentialRampToValueAtTime(0.08, context.currentTime + 0.02); gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + 0.22); oscillator.connect(gain); gain.connect(context.destination); oscillator.start(); oscillator.stop(context.currentTime + 0.24);
}

function updateSensor() {
  const pulse = document.getElementById('hr'); const rr = document.getElementById('rr'); const spo2 = document.getElementById('spo2');
  pulse.value = Math.max(70, Math.round(Number(pulse.value || 92) + (Math.random() * 8 - 4))); rr.value = Math.max(12, Math.round(Number(rr.value || 18) + (Math.random() * 3 - 1))); spo2.value = Math.max(86, Math.min(99, Math.round(Number(spo2.value || 96) + (Math.random() * 2 - 1)))); recalculate();
}
sensorToggle.addEventListener('click', () => { if (sensorTimer) { clearInterval(sensorTimer); sensorTimer = null; sensorToggle.textContent = 'Start live sensor'; document.getElementById('sensor-status').textContent = 'Manual charting mode'; } else { sensorTimer = setInterval(updateSensor, 2000); sensorToggle.textContent = 'Stop live sensor'; document.getElementById('sensor-status').textContent = 'Streaming simulated HR, RR, and SpO₂ every 2 seconds'; updateSensor(); } });

document.querySelectorAll('.preset-btn').forEach((button) => button.addEventListener('click', () => applyPreset(button.dataset.preset)));
document.getElementById('reset-btn').addEventListener('click', () => { form.reset(); applyPreset('stable'); saveConfirmation.classList.add('hidden'); });
simulateSepsisButton?.addEventListener('click', () => {
  if (!activePatientId) return;
  applyPreset('critical');
  simulateSepsisButton.disabled = true;
  simulateSepsisButton.textContent = 'Saving sepsis spike...';
  form.requestSubmit();
  window.setTimeout(() => {
    simulateSepsisButton.disabled = false;
    simulateSepsisButton.innerHTML = '<i data-lucide="siren" class="mr-2 inline w-4 h-4"></i>Simulate sepsis spike';
    lucide.createIcons();
  }, 1200);
});

const addPatientButton = document.getElementById('add-patient-btn');
const addPatientForm = document.getElementById('add-patient-form');
const addPatientFeedback = document.getElementById('add-patient-feedback');
addPatientButton.addEventListener('click', () => { addPatientForm.hidden = !addPatientForm.hidden; if (!addPatientForm.hidden) addPatientForm.querySelector('input').focus(); });
addPatientForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(addPatientForm));
  const response = await fetch('/api/patients', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  const result = await response.json();
  if (!response.ok) { addPatientFeedback.textContent = result.error || 'Could not create patient.'; addPatientFeedback.className = 'text-xs text-[#ffb4a8]'; return; }
  addPatientFeedback.textContent = 'Patient created. Refreshing list…'; addPatientFeedback.className = 'text-xs text-[#a7c957]'; window.setTimeout(() => window.location.reload(), 350);
});

deletePatientButton.addEventListener('click', async () => {
  if (!activePatientId) return;
  const patientName = heading.textContent;
  if (!window.confirm(`Delete ${patientName}? This removes the patient, saved vitals, and alerts permanently.`)) return;
  deletePatientButton.disabled = true;
  try {
    const response = await fetch(`/api/patients/${activePatientId}`, { method: 'DELETE' });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not delete patient.');
    window.location.reload();
  } catch (error) {
    saveConfirmation.textContent = error.message;
    saveConfirmation.className = 'text-status-critical text-sm font-medium';
    saveConfirmation.classList.remove('hidden');
    deletePatientButton.disabled = false;
  }
});

async function openExportChart() {
  const response = await fetch(`/api/patients/${activePatientId || 1}/vitals`);
  const rows = await response.json();
  document.getElementById('export-table').innerHTML = `<table class="w-full text-left text-sm"><thead><tr class="border-b"><th class="p-2">Time</th><th class="p-2">HR</th><th class="p-2">BP</th><th class="p-2">Temp</th><th class="p-2">SpO₂</th><th class="p-2">NEWS2</th><th class="p-2">Sign-off</th></tr></thead><tbody>${rows.map((row) => `<tr class="border-b border-slate-100"><td class="p-2">${new Date(row.recorded_at).toLocaleTimeString()}</td><td class="p-2">${row.payload.pulse}</td><td class="p-2">${row.payload.systolic_bp}/${row.payload.diastolic_bp || '—'}</td><td class="p-2">${row.payload.temperature}°C</td><td class="p-2">${row.payload.spo2}%</td><td class="p-2 font-semibold">${row.news2_total}</td><td class="p-2">R. Chen</td></tr>`).join('')}</tbody></table>`;
  const modal = document.getElementById('export-modal'); modal.classList.remove('hidden'); modal.classList.add('flex');
}
document.getElementById('export-chart-btn')?.addEventListener('click', openExportChart);
document.querySelectorAll('.close-export').forEach((button) => button.addEventListener('click', () => { const modal = document.getElementById('export-modal'); modal.classList.add('hidden'); modal.classList.remove('flex'); }));
document.getElementById('print-chart')?.addEventListener('click', () => window.print());
familyLinkButton.addEventListener('click', () => window.open(`/family/${activePatientId}`, '_blank', 'noopener'));
document.getElementById('save-sbar').addEventListener('click', async () => { const fields = ['situation', 'background', 'assessment', 'recommendation']; const payload = Object.fromEntries(fields.map((field) => [field, document.getElementById(`sbar-${field}`).value])); const response = await fetch(`/api/patients/${activePatientId}/handoff`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }); const result = await response.json(); const feedback = document.getElementById('sbar-feedback'); feedback.textContent = response.ok ? 'SBAR handoff saved to the patient record.' : result.error; feedback.className = `mt-3 text-xs ${response.ok ? 'text-status-stable' : 'text-status-critical'}`; });
 
function currentToggleValue(name) {
  const active = document.querySelector(`.toggle-btn[data-name="${name}"][aria-pressed="true"]`);
  return active ? active.dataset.value : null;
}
 
function readVitals() {
  return {
    respiration_rate: parseFloat(document.getElementById('rr').value),
    spo2: parseFloat(document.getElementById('spo2').value),
    on_oxygen: currentToggleValue('on_oxygen') === '1',
    systolic_bp: parseFloat(document.getElementById('sbp').value),
    pulse: parseFloat(document.getElementById('hr').value),
    consciousness: currentToggleValue('consciousness') || 'ALERT',
    temperature: parseFloat(document.getElementById('temp').value),
    blood_sugar: parseFloat(document.getElementById('blood-sugar')?.value),
    urine_output: parseFloat(document.getElementById('urine-output')?.value),
  };
}
 
function recalculate() {
  const vitals = readVitals();
  const { total, breakdown, riskBand } = calculateNEWS2(vitals);
 
  // Per-field score chips — lets the nurse see *why* the total is what it
  // is, rather than trusting a black-box number under time pressure.
  Object.entries(breakdown).forEach(([field, score]) => {
    const chip = document.querySelector(`.score-chip[data-field="${field}"]`);
    if (chip) {
      chip.textContent = Number.isFinite(score) ? score : '—';
      chip.className = `score-chip font-semibold ${score >= 3 ? 'text-status-critical' : score >= 1 ? 'text-status-watch' : 'text-status-stable'}`;
    }
  });
 
  totalEl.textContent = total;
 
  summaryBox.classList.remove('status-rail--stable', 'status-rail--watch', 'status-rail--critical', 'alert-pulse');
  if (riskBand === 'HIGH' || total >= ALERT_THRESHOLD) {
    summaryBox.classList.add('status-rail--critical', 'alert-pulse');
    bandEl.textContent = 'HIGH — urgent clinical review';
    bandEl.className = 'text-sm font-semibold pb-1 text-status-critical';
  } else if (riskBand === 'MEDIUM') {
    summaryBox.classList.add('status-rail--watch');
    bandEl.textContent = 'MEDIUM — increase monitoring frequency';
    bandEl.className = 'text-sm font-semibold pb-1 text-status-watch';
  } else {
    summaryBox.classList.add('status-rail--stable');
    bandEl.textContent = 'LOW — routine monitoring';
    bandEl.className = 'text-sm font-semibold pb-1 text-status-stable';
  }
 
  if (total >= ALERT_THRESHOLD) {
    alertNoteEl.textContent = `This will page the covering doctor: combined score ≥ ${ALERT_THRESHOLD}.`;
    alertNoteEl.classList.remove('hidden');
  } else {
    alertNoteEl.classList.add('hidden');
  }
  if (total >= 7 && !lastCriticalState) playCriticalChime();
  lastCriticalState = total >= 7;
  updateFeedback('spo2', Number(vitals.spo2) < 95, 'Abnormal (expected: 95–100%)');
  updateFeedback('hr', Number(vitals.pulse) > 120 || Number(vitals.pulse) < 50, 'Abnormal (plan threshold: 50–120 bpm)');
  updateFeedback('rr', Number(vitals.respiration_rate) > 20 || Number(vitals.respiration_rate) < 12, 'Abnormal (expected: 12–20 /min)');
  updateFeedback('blood-sugar', Number(vitals.blood_sugar) < 70 || Number(vitals.blood_sugar) > 180, 'Review (expected: 70–180 mg/dL)');
  Object.keys(vitalRanges).forEach((id) => updateRangeFeedback(id));
}

function updateFeedback(id, abnormal, message) {
  const input = document.getElementById(id);
  const feedback = document.getElementById(`${id}-score`) || input?.nextElementSibling;
  if (!input || !feedback || !input.value) return;
  input.classList.toggle('border-status-critical', abnormal);
  feedback.textContent = abnormal ? message : 'Within expected range';
  feedback.className = `field-feedback text-xs mt-1 ${abnormal ? 'text-status-critical font-semibold' : 'text-status-stable'}`;
}

const vitalRanges = {
  rr: { label: 'Respiratory rate', unit: '/min', below: (value) => value < 12, above: (value) => value >= 21 && value <= 24, critical: (value) => value >= 25 },
  spo2: { label: 'SpO₂', unit: '%', below: (value) => value < 95, critical: (value) => value <= 92 },
  hr: { label: 'Heart rate', unit: 'bpm', below: (value) => value < 60, above: (value) => value >= 101 && value <= 130, critical: (value) => value >= 131 },
  sbp: { label: 'Systolic BP', unit: 'mmHg', below: (value) => value < 90, above: (value) => value >= 121 && value <= 139, critical: (value) => value >= 140 },
  dbp: { label: 'Diastolic BP', unit: 'mmHg', below: (value) => value < 60, above: (value) => value >= 81 && value <= 89, critical: (value) => value >= 90 },
  temp: { label: 'Temperature', unit: '°C', below: (value) => value < 36, above: (value) => value >= 38.1 && value <= 39, critical: (value) => value >= 39.1 },
};

function updateRangeFeedback(id) {
  const input = document.getElementById(id); const range = vitalRanges[id]; const feedback = document.getElementById(`${id}-feedback`) || input?.closest('.vital-card')?.querySelector('.range-feedback');
  if (!input || !range || !feedback || input.value === '') return;
  const value = Number(input.value); let state = 'normal'; let message = 'Normal range';
  if (range.critical?.(value)) { state = 'critical'; message = `Critical: ${range.label} ${value}${range.unit}`; }
  else if (range.above?.(value)) { state = 'above'; message = `Above normal: ${range.label} ${value}${range.unit}`; }
  else if (range.below?.(value)) { state = 'below'; message = `Below normal: ${range.label} ${value}${range.unit}`; }
  input.classList.remove('range-below', 'range-above', 'range-critical'); if (state !== 'normal') input.classList.add(`range-${state}`);
  feedback.textContent = message; feedback.className = `range-feedback mt-1 text-xs font-semibold ${state === 'critical' ? 'text-status-critical' : state === 'above' ? 'text-status-watch' : state === 'below' ? 'text-blue-700' : 'text-status-stable'}`;
}

Object.keys(vitalRanges).forEach((id) => document.getElementById(id)?.addEventListener('input', () => updateRangeFeedback(id)));
 
form.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!activePatientId) return;
 
  const saveBtn = document.getElementById('save-btn');
  saveBtn.disabled = true;
  saveBtn.textContent = 'Saving…';
 
  try {
    const res = await fetch(`/api/patients/${activePatientId}/vitals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(readVitals()),
    });
    const result = await res.json();
 
    if (!res.ok) throw new Error(result.error || 'Save failed');
 
    saveConfirmation.textContent = result.alert_fired
      ? `Saved. Alert sent to doctor — ${result.alert_fired.reason}.`
      : 'Saved.';
    saveConfirmation.classList.remove('hidden');
  } catch (err) {
    saveConfirmation.textContent = `Could not save: ${err.message}`;
    saveConfirmation.classList.remove('hidden');
    saveConfirmation.classList.remove('text-status-stable');
    saveConfirmation.classList.add('text-status-critical');
  } finally {
    saveBtn.disabled = false;
    saveBtn.textContent = 'Save vitals';
  }
});

// Open the first assigned bed immediately so the primary workflow is visible.
const firstPatient = document.querySelector('.patient-item');
if (firstPatient) selectPatient(firstPatient);