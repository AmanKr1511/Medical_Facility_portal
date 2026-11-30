import { api } from '../../../core/api/client';
import { INITIAL_APPOINTMENTS } from './mock';

const DEFAULT_DOCTOR_INFO = {
  name: 'Dr. Doom',
  speciality: 'General Physician & Internal Medicine',
  room: 'OPD Room 102',
  phone: '+91 9876500001',
  email: 'doctor@iitrpr.ac.in',
};

const BACKEND_TO_UI_STATUS = {
  BOOKED: 'Waiting',
  IN_PROGRESS: 'In Progress',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
  NO_SHOW: 'Reschedule',
};

const UI_TO_BACKEND_STATUS = {
  Waiting: 'BOOKED',
  'In Progress': 'IN_PROGRESS',
  Consulting: 'IN_PROGRESS',
  Completed: 'COMPLETED',
  Cancelled: 'CANCELLED',
  Reschedule: 'NO_SHOW',
};

function formatTimeDisplay(timeStr) {
  if (!timeStr) return '10:00 AM';
  const parts = timeStr.split(':');
  const hh = parseInt(parts[0], 10);
  const mm = parts[1] || '00';
  const period = hh >= 12 ? 'PM' : 'AM';
  const hour12 = hh % 12 === 0 ? 12 : hh % 12;
  return `${String(hour12).padStart(2, '0')}:${mm} ${period}`;
}

export function mapBackendAppointment(item, index = 0) {
  const gender = item.gender || 'Male';
  const age = item.age || 21;
  return {
    id: String(item.id),
    sNo: index + 1,
    tokenNumber: item.token_number,
    patientName: item.patient_name,
    patientEmail: item.patient_email || '',
    patientCategory: item.patient_category || 'Student',
    detailsSub: `${item.opd_number || 'OPD'} | ${age}y | ${gender}`,
    age,
    gender,
    institutionId: item.roll_no || '',
    courseDepartment: item.program || item.department || '',
    hostel: item.hostel || '',
    contact: item.phone || '',
    fatherHusbandName: item.father_husband_name || '',
    opdNumber: item.opd_number || '',
    date: item.appointment_date,
    time: formatTimeDisplay(item.appointment_time),
    status: BACKEND_TO_UI_STATUS[item.status] || 'Waiting',
    isEmergency: Boolean(item.is_emergency),
    allergies: item.allergies || 'No known allergies',
    currentMedicines: item.current_medicines || 'None',
    pastIllness: item.past_illness || 'None',
    reports: [],
    complaints:
      Array.isArray(item.complaints) && item.complaints.length > 0
        ? item.complaints
        : [{ complaint: item.reason || 'Routine OPD Examination', duration: 'Today' }],
    examination: item.examination || null,
    diagnosis: item.diagnosis || '',
    prescriptions: Array.isArray(item.prescribed_medicines)
      ? item.prescribed_medicines.map((m, mIdx) => ({
          id: `rx-${item.id}-${mIdx}`,
          name: m.name,
          strength: m.strength || '500 mg',
          dose: '1',
          timesPerDay: '3',
          days: m.duration_days || 3,
          instructions: m.dosage_frequency || 'After food',
        }))
      : [],
    selectedTests: Array.isArray(item.selected_tests) ? item.selected_tests : [],
    notes: item.doctor_notes || '',
  };
}

export async function fetchDoctorQueue() {
  const queue = await api.get('/clinical/queue/');
  if (!Array.isArray(queue)) return [];
  return queue.map((item, idx) => mapBackendAppointment(item, idx));
}

export async function updateBackendAppointmentStatus(id, uiStatus) {
  if (!/^\d+$/.test(String(id))) return null;
  const backendStatus = UI_TO_BACKEND_STATUS[uiStatus];
  if (!backendStatus) return null;
  return api.patch(`/clinical/appointments/${id}/status/`, { status: backendStatus });
}

export async function submitBackendConsultation(appointmentId, payload) {
  if (!/^\d+$/.test(String(appointmentId))) {
    throw new Error('Cannot submit mock appointment to backend.');
  }
  return api.post(`/clinical/appointments/${appointmentId}/consultation/`, payload);
}

export async function sendBackendOpdSlip(appointmentId, payload) {
  if (!/^\d+$/.test(String(appointmentId))) {
    return null;
  }
  return api.post(`/clinical/appointments/${appointmentId}/send-slip/`, payload);
}

export async function getDoctorInfo() {
  try {
    const profile = await api.get('/accounts/profile/doctor/');
    return {
      name: profile.name ? `Dr. ${profile.name.replace(/^Dr\.?\s+/i, '')}` : DEFAULT_DOCTOR_INFO.name,
      speciality: profile.specialization || DEFAULT_DOCTOR_INFO.speciality,
      room: profile.cabin || DEFAULT_DOCTOR_INFO.room,
      phone: profile.phone || DEFAULT_DOCTOR_INFO.phone,
      email: profile.email || DEFAULT_DOCTOR_INFO.email,
    };
  } catch {
    return DEFAULT_DOCTOR_INFO;
  }
}

export async function getTodayAppointments() {
  try {
    const queue = await api.get('/clinical/queue/');
    if (Array.isArray(queue) && queue.length > 0) {
      return queue.map((item) => ({
        id: String(item.id),
        tokenNumber: String(item.token_number),
        patientId: item.roll_no || `P-${item.id}`,
        patientName: item.patient_name,
        age: item.age || 21,
        gender: item.patient_category || 'Student',
        time: formatTimeDisplay(item.appointment_time),
        complaint: item.reason || 'Routine OPD Examination',
        status: item.status === 'BOOKED' ? 'Waiting' : item.status,
        vitals: { bp: '120/80', pulse: '78 bpm', temp: '98.6 °F' },
      }));
    }
    return [...INITIAL_APPOINTMENTS];
  } catch {
    return [...INITIAL_APPOINTMENTS];
  }
}

export async function getRecentPrescriptions() {
  try {
    const queue = await api.get('/clinical/queue/');
    if (Array.isArray(queue) && queue.length > 0) {
      return queue
        .filter((item) => item.status === 'COMPLETED' || item.has_prescription)
        .map((item) => ({
          id: String(item.id),
          patientName: item.patient_name,
          diagnosis: item.diagnosis || item.reason || 'Prescription issued',
          time: formatTimeDisplay(item.appointment_time),
        }));
    }
    return [];
  } catch {
    return [];
  }
}
