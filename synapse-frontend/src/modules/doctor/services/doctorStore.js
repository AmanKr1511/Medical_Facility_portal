import { INITIAL_APPOINTMENTS, INITIAL_TEMPLATES } from './mock';

const APPOINTMENTS_KEY = 'synapse.doctor.appointments';
const TEMPLATES_KEY = 'synapse.doctor.templates';
const OPD_SLIPS_KEY = 'synapse.doctor.finalized_slips';
const PHARMACY_QUEUE_KEY = 'synapse.pharmacy.external_queue';

function load(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function save(key, data) {
  try {
    localStorage.setItem(key, JSON.stringify(data));
  } catch {
    /* ignore */
  }
}

/**
 * Normalizes appointment list according to the strict rule:
 * - At most ONE patient in active queue can have status 'In Progress'
 * - That single 'In Progress' patient MUST be placed at the very top (index 0, S.No. 1)
 * - All other active patients must be in 'Waiting' or 'Reschedule' status
 * - Rescheduled patients are kept at the end of the active queue
 */
export function normalizeAppointments(rawList) {
  if (!Array.isArray(rawList)) return [];

  const active = [];
  const completedOrCancelled = [];

  rawList.forEach((item) => {
    if (item.status === 'Completed' || item.status === 'Cancelled') {
      completedOrCancelled.push(item);
    } else {
      active.push(item);
    }
  });

  // Find the first patient that is 'In Progress' or 'Consulting'
  const inProgressIndex = active.findIndex(
    (a) => a.status === 'In Progress' || a.status === 'Consulting'
  );

  let inProgressPatient = null;
  const waitingOrRescheduled = [];

  active.forEach((item, idx) => {
    if (idx === inProgressIndex) {
      inProgressPatient = { ...item, status: 'In Progress' };
    } else {
      // Any other active patient can only be 'Waiting' or 'Reschedule'
      const status = item.status === 'Reschedule' ? 'Reschedule' : 'Waiting';
      waitingOrRescheduled.push({ ...item, status });
    }
  });

  const waitingList = waitingOrRescheduled.filter((a) => a.status === 'Waiting');
  const rescheduleList = waitingOrRescheduled.filter((a) => a.status === 'Reschedule');

  // Construct active list: 1. In Progress at the very top, 2. Waiting, 3. Reschedule
  const activeSorted = [];
  if (inProgressPatient) {
    activeSorted.push(inProgressPatient);
  }
  activeSorted.push(...waitingList);
  activeSorted.push(...rescheduleList);

  return [...activeSorted, ...completedOrCancelled].map((item, idx) => ({
    ...item,
    sNo: idx + 1,
  }));
}

export function getAppointments() {
  const loaded = load(APPOINTMENTS_KEY, INITIAL_APPOINTMENTS);
  const normalized = normalizeAppointments(loaded);
  save(APPOINTMENTS_KEY, normalized);
  return normalized;
}

export function saveAppointments(list) {
  const normalized = normalizeAppointments(list);
  save(APPOINTMENTS_KEY, normalized);
  return normalized;
}

export function getAppointmentById(id) {
  const list = getAppointments();
  return list.find((a) => String(a.id) === String(id)) ?? list[0] ?? null;
}

export function updateAppointmentStatus(id, newStatus) {
  const list = [...getAppointments()];
  const index = list.findIndex((a) => String(a.id) === String(id));
  if (index === -1) return list;

  const target = { ...list[index], status: newStatus };

  if (newStatus === 'In Progress') {
    // 1. Any other active patient is reverted to 'Waiting'
    const others = list
      .filter((a) => String(a.id) !== String(id))
      .map((a) => {
        if (a.status === 'In Progress' || a.status === 'Consulting') {
          return { ...a, status: 'Waiting' };
        }
        return a;
      });

    // 2. Separate active (waiting / reschedule) and completed/cancelled
    const activeWaiting = others.filter((a) => a.status === 'Waiting');
    const activeReschedule = others.filter((a) => a.status === 'Reschedule');
    const completedOrCancelled = others.filter(
      (a) => a.status === 'Completed' || a.status === 'Cancelled'
    );

    // 3. Move the single 'In Progress' patient to the very top (index 0, S.No 1)
    const reordered = [target, ...activeWaiting, ...activeReschedule, ...completedOrCancelled];
    const updated = reordered.map((item, idx) => ({ ...item, sNo: idx + 1 }));
    save(APPOINTMENTS_KEY, updated);
    return updated;
  }

  if (newStatus === 'Reschedule') {
    target.status = 'Reschedule';
    const others = list.filter((a) => String(a.id) !== String(id));
    const activeWaiting = others.filter(
      (a) => a.status === 'In Progress' || a.status === 'Waiting'
    );
    const activeReschedule = others.filter((a) => a.status === 'Reschedule');
    const completedOrCancelled = others.filter(
      (a) => a.status === 'Completed' || a.status === 'Cancelled'
    );

    // Put rescheduled patient at the end of the active queue
    const reordered = [...activeWaiting, ...activeReschedule, target, ...completedOrCancelled];
    const updated = reordered.map((item, idx) => ({ ...item, sNo: idx + 1 }));
    save(APPOINTMENTS_KEY, updated);
    return updated;
  }

  if (newStatus === 'Waiting') {
    target.status = 'Waiting';
    list[index] = target;
    const normalized = normalizeAppointments(list);
    save(APPOINTMENTS_KEY, normalized);
    return normalized;
  }

  if (newStatus === 'Completed' || newStatus === 'Cancelled') {
    target.status = newStatus;
    list[index] = target;
    const normalized = normalizeAppointments(list);
    save(APPOINTMENTS_KEY, normalized);
    return normalized;
  }

  list[index] = target;
  const normalized = normalizeAppointments(list);
  save(APPOINTMENTS_KEY, normalized);
  return normalized;
}

export function rescheduleCurrentAppointment() {
  const list = [...getAppointments()];
  const inProgressIndex = list.findIndex((a) => a.status === 'In Progress');
  if (inProgressIndex === -1) return list;

  const target = { ...list[inProgressIndex], status: 'Reschedule' };
  list.splice(inProgressIndex, 1);

  const activeOthers = list.filter(
    (a) => a.status !== 'Completed' && a.status !== 'Cancelled'
  );
  const completedOrCancelled = list.filter(
    (a) => a.status === 'Completed' || a.status === 'Cancelled'
  );

  const reordered = [...activeOthers, target, ...completedOrCancelled];
  const updated = reordered.map((item, idx) => ({ ...item, sNo: idx + 1 }));
  save(APPOINTMENTS_KEY, updated);
  return updated;
}

export function rescheduleAllAppointments() {
  const list = getAppointments();
  const updated = list.map((a) => {
    if (a.status !== 'Completed' && a.status !== 'Cancelled') {
      return { ...a, status: 'Reschedule' };
    }
    return a;
  });
  const resequenced = updated.map((item, idx) => ({ ...item, sNo: idx + 1 }));
  save(APPOINTMENTS_KEY, resequenced);
  return resequenced;
}

export function createEmergencyAppointment(payload = {}) {
  const list = getAppointments();
  const timeStr = new Date().toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
  });
  const dateStr = new Date().toLocaleDateString('en-GB');

  // Any other active patient reverts to Waiting
  const normalizedOthers = list.map((a) => {
    if (a.status === 'In Progress' || a.status === 'Consulting') {
      return { ...a, status: 'Waiting' };
    }
    return a;
  });

  const emergencyApt = {
    id: `emg-${Date.now()}`,
    sNo: 1,
    patientName: payload.patientName || 'Emergency Patient',
    patientCategory: 'Emergency',
    detailsSub: `EMERGENCY | ${payload.triage || 'Critical (Red)'} | ${payload.age || '25'}y | ${payload.gender || 'Male'}`,
    age: payload.age || 25,
    gender: payload.gender || 'Male',
    institutionId: `EMG-${Date.now().toString().slice(-4)}`,
    courseDepartment: 'Emergency Medicine',
    hostel: 'Emergency Ward',
    contact: '01881-235193',
    fatherHusbandName: 'N/A',
    opdNumber: `EMG-${Math.floor(1000 + Math.random() * 9000)}`,
    date: dateStr,
    time: timeStr,
    status: 'In Progress',
    allergies: payload.allergies || 'Unknown (Emergency Intake)',
    currentMedicines: 'None reported',
    pastIllness: 'N/A',
    reports: [],
    complaints: [
      {
        complaint: payload.complaint || 'Acute Emergency Presentation',
        duration: 'Immediate',
      },
    ],
    examination: {
      temperature: payload.vitals?.temp || '99.2',
      bp: payload.vitals?.bp || '135/88',
      pulse: payload.vitals?.pulse || '110',
      spo2: payload.vitals?.spo2 || '94',
      oe: 'Acute distress, stabilized with emergency triage protocol',
      remarks: payload.treatment || 'Immediate intervention administered on arrival',
    },
    diagnosis: payload.diagnosis || payload.complaint || 'Acute Emergency Stabilization',
    prescriptions: payload.prescriptions || [],
    selectedTemplate: '',
    selectedTests: payload.tests || ['ECG', 'CBC', 'Blood Glucose Fasting'],
    notes: payload.treatment
      ? `Immediate Interventions: ${payload.treatment}`
      : 'Emergency patient attended immediately under critical triage protocol.',
    isEmergency: true,
  };

  const updated = [emergencyApt, ...normalizedOthers].map((item, idx) => ({
    ...item,
    sNo: idx + 1,
  }));
  save(APPOINTMENTS_KEY, updated);
  return emergencyApt;
}

export function updateAppointmentConsultation(id, updates) {
  const list = getAppointments();
  const updated = list.map((a) => (String(a.id) === String(id) ? { ...a, ...updates } : a));
  saveAppointments(updated);
  return updated.find((a) => String(a.id) === String(id));
}

export function finalizeOpdSlip(appointmentId, opdData, deliveryOption, extraMeta = {}) {
  // 1. Mark appointment as completed
  const appointments = getAppointments().map((a) => {
    if (String(a.id) === String(appointmentId)) {
      return {
        ...a,
        status: 'Completed',
        finalizedOpdSlip: {
          ...opdData,
          deliveryOption,
          emailDispatched: Boolean(extraMeta?.emailed),
          recipientEmail: extraMeta?.recipient_email || opdData.patientEmail || '',
          finalizedAt: new Date().toISOString(),
        },
      };
    }
    return a;
  });
  saveAppointments(appointments);

  // 2. Save to patient records
  const slips = load(OPD_SLIPS_KEY, []);
  slips.push({
    id: `slip-${Date.now()}`,
    appointmentId,
    patientName: opdData.patientName,
    patientEmail: extraMeta?.recipient_email || opdData.patientEmail || '',
    date: opdData.date,
    deliveryOption,
    emailDispatched: Boolean(extraMeta?.emailed),
    data: opdData,
  });
  save(OPD_SLIPS_KEY, slips);

  // 3. If Send to Pharmacist/Pharmacy or Send to Both, send prescription to pharmacy queue
  if (
    deliveryOption === 'pharmacy' ||
    deliveryOption === 'pharmacist' ||
    deliveryOption === 'both'
  ) {
    const pharmaQueue = load(PHARMACY_QUEUE_KEY, []);
    pharmaQueue.push({
      id: `ph-q-${Date.now()}`,
      studentName: opdData.patientName,
      time: opdData.time || '11:24 AM',
      medicines: (opdData.prescriptions || []).map(
        (m) => `${m.name} ${m.strength || ''} - ${m.dose || '1'} (${m.instructions || ''})`
      ),
      diagnosis: opdData.diagnosis,
      doctorName: opdData.doctorName || 'Dr. Doom',
    });
    save(PHARMACY_QUEUE_KEY, pharmaQueue);
  }

  return true;
}

export function getTemplates() {
  return load(TEMPLATES_KEY, INITIAL_TEMPLATES);
}

export function saveTemplates(templates) {
  save(TEMPLATES_KEY, templates);
}

export function addTemplate(template) {
  const templates = getTemplates();
  const newTpl = {
    ...template,
    id: `tpl-${Date.now()}`,
  };
  const updated = [newTpl, ...templates];
  saveTemplates(updated);
  return updated;
}

export function updateTemplate(id, updates) {
  const templates = getTemplates();
  const updated = templates.map((t) => (t.id === id ? { ...t, ...updates } : t));
  saveTemplates(updated);
  return updated;
}

export function deleteTemplate(id) {
  const templates = getTemplates();
  const updated = templates.filter((t) => t.id !== id);
  saveTemplates(updated);
  return updated;
}

export function getDoctorStats(appointmentsList) {
  const list = appointmentsList ?? getAppointments();
  const waitingCount = list.filter((a) => a.status === 'Waiting').length;
  const inProgressCount = list.filter(
    (a) => a.status === 'In Progress' || a.status === 'Consulting'
  ).length;
  const completedCount = list.filter((a) => a.status === 'Completed').length;
  const rescheduleCount = list.filter((a) => a.status === 'Reschedule').length;
  const cancelledCount = list.filter((a) => a.status === 'Cancelled').length;

  return {
    totalAppointments: list.length || 12,
    consulting: inProgressCount,
    waiting: waitingCount,
    completed: completedCount,
    cancelled: cancelledCount,
    reschedule: rescheduleCount,
  };
}
