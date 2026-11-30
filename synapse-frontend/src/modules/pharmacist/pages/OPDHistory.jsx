import { useState } from 'react';
import { useAsync } from '../../../core/hooks/useAsync';
import { AsyncView, Button, Modal, Section } from '../../../core/ui';
import { formatDate } from '../../../core/utils/date';
import IITRoparLogo from '../../doctor/components/IITRoparLogo';
import SearchableTable from '../components/SearchableTable';
import { getOPDHistory } from '../services/pharmacistService';

const EMPTY_OPD_NUMBER = '';

export default function OPDHistory() {
  const [opdNumber, setOPDNumber] = useState(EMPTY_OPD_NUMBER);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const opdHistory = useAsync(() => getOPDHistory(opdNumber), [opdNumber]);

  const opdColumns = [
    { key: 'opdNumber', header: 'OPD Number', width: '20%' },
    { key: 'patientName', header: 'Patient Name', width: '28%' },
    { key: 'doctorName', header: 'Doctor', width: '20%' },
    { key: 'visitTime', header: 'Visit Date', width: '16%' },
    {
      key: 'action',
      header: 'OPD Slip',
      width: '16%',
      render: (row) => (
        <Button size="sm" variant="outline" onClick={() => setSelectedRecord(row)}>
          View OPD Slip
        </Button>
      ),
    },
  ];

  return (
    <div className="pharmacist-page">
      <Section title="OPD History" className="section--first">
        <AsyncView
          loading={opdHistory.loading}
          error={opdHistory.error}
          onRetry={opdHistory.reload}
        >
          {opdHistory.data && opdHistory.data.length > 0 ? (
            <SearchableTable
              onSearch={(value) => {
                setOPDNumber(value);
              }}
              state={opdHistory}
              columns={opdColumns}
              searchKey="opdNumber"
              searchPlaceholder="Search by OPD Number"
              emptyMessage="No OPD records available."
            />
          ) : (
            <div className="state-msg">
              {opdHistory.error ? (
                <>
                  <p>Failed to load OPD history.</p>
                  <button
                    onClick={opdHistory.reload}
                    className="btn btn--outline"
                  >
                    Retry
                  </button>
                </>
              ) : (
                <p>No OPD records available.</p>
              )}
            </div>
          )}
        </AsyncView>
      </Section>

      {selectedRecord && (
        <Modal
          title="Digital OPD Slip"
          onClose={() => setSelectedRecord(null)}
          width="920px"
        >
          <div className="opd-sheet">
            <div className="opd-inst-header">
              <div className="opd-logo-cell">
                <IITRoparLogo size={88} />
              </div>
              <div className="opd-header-text">
                <div className="opd-inst-banner">INDIAN INSTITUTE OF TECHNOLOGY ROPAR</div>
                <div className="opd-inst-address">
                  Medical Center / Rupnagar-140001, Punjab, India
                </div>
                <div className="opd-inst-contact">
                  Medical Centre Emergency Contact No. 01881-235193, 90410-53926
                </div>
              </div>
            </div>

            <h1 className="opd-main-title">OPD SLIP</h1>

            <div className="opd-patient-meta">
              <div className="opd-meta-row">
                <div className="opd-meta-item flex-2">
                  <span className="opd-label">Name</span>
                  <span className="opd-value-underline">{selectedRecord.patientName || '-'}</span>
                </div>
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">IPD/OPD No.</span>
                  <span className="opd-value-underline">{selectedRecord.opdNumber || '-'}</span>
                </div>
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Date</span>
                  <span className="opd-value-underline">
                    {selectedRecord.visitTime ? formatDate(selectedRecord.visitTime) : '-'}
                  </span>
                </div>
              </div>

              <div className="opd-meta-row">
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Father's/Husband's Name</span>
                  <span className="opd-value-underline">
                    {selectedRecord.fatherHusbandName || '-'}
                  </span>
                </div>
              </div>

              <div className="opd-meta-row">
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Age</span>
                  <span className="opd-value-underline">{selectedRecord.age || '-'}</span>
                </div>
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Gender</span>
                  <span className="opd-value-underline">{selectedRecord.gender || '-'}</span>
                </div>
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Department</span>
                  <span className="opd-value-underline">{selectedRecord.department || '-'}</span>
                </div>
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Entry No.</span>
                  <span className="opd-value-underline">{selectedRecord.rollNo || '-'}</span>
                </div>
              </div>

              <div className="opd-categories-row">
                {['Faculty', 'Staff', 'Family', 'Student'].map((cat) => {
                  const isChecked = (selectedRecord.patientCategory || 'Student') === cat;
                  return (
                    <label key={cat} className="opd-checkbox-label">
                      <span>{cat}</span>
                      <span className={`opd-fake-box ${isChecked ? 'is-checked' : ''}`}>
                        {isChecked ? '✔' : ''}
                      </span>
                    </label>
                  );
                })}
              </div>

              <div className="opd-meta-row opd-diagnosis-row">
                <div className="opd-meta-item flex-1">
                  <span className="opd-label">Diagnosis</span>
                  <span className="opd-value-underline bold">
                    {selectedRecord.diagnosis || 'Routine consultation'}
                  </span>
                </div>
              </div>
            </div>

            <div className="opd-clinical-table">
              <div className="opd-col-reports">
                <div className="opd-col-header">Date/Reports</div>
                <div className="opd-reports-content">
                  {selectedRecord.examination && Object.keys(selectedRecord.examination).length > 0 ? (
                    <>
                      {selectedRecord.examination.bp && (
                        <div className="opd-vital-item">
                          <span className="opd-vital-label">BP</span>
                          <span className="opd-vital-val">{selectedRecord.examination.bp} mmHg</span>
                        </div>
                      )}
                      {selectedRecord.examination.pulse && (
                        <div className="opd-vital-item">
                          <span className="opd-vital-label">PR</span>
                          <span className="opd-vital-val">{selectedRecord.examination.pulse} /min</span>
                        </div>
                      )}
                      {selectedRecord.examination.temperature && (
                        <div className="opd-vital-item">
                          <span className="opd-vital-label">Temp</span>
                          <span className="opd-vital-val">{selectedRecord.examination.temperature} °F</span>
                        </div>
                      )}
                      {selectedRecord.examination.spo2 && (
                        <div className="opd-vital-item">
                          <span className="opd-vital-label">SpO₂</span>
                          <span className="opd-vital-val">{selectedRecord.examination.spo2} %</span>
                        </div>
                      )}
                      {selectedRecord.examination.oe && (
                        <div className="opd-vital-item">
                          <span className="opd-vital-label">O/E</span>
                          <span className="opd-vital-val">{selectedRecord.examination.oe}</span>
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="opd-report-row">
                      <span className="opd-report-date">
                        {selectedRecord.visitTime ? formatDate(selectedRecord.visitTime) : '-'}
                      </span>
                      <span className="opd-report-desc">
                        OPD Consultation – Dr. {String(selectedRecord.doctorName || '').replace(/^Dr\.?\s+/i, '')}
                      </span>
                    </div>
                  )}
                  <div className="opd-blank-lines">
                    <div className="opd-line"></div>
                    <div className="opd-line"></div>
                    <div className="opd-line"></div>
                    <div className="opd-line"></div>
                  </div>
                </div>
              </div>

              <div className="opd-col-treatment">
                <div className="opd-col-header">Notes & Treatment</div>
                <div className="opd-treatment-content">
                  <p className="opd-complaints-line">
                    C/o – {selectedRecord.complaint || 'Routine consultation'}.
                  </p>
                  <div className="opd-adv-section">
                    <strong className="opd-adv-heading">Adv:</strong>
                    <ul className="opd-adv-list">
                      {selectedRecord.doctorNotes && <li>{selectedRecord.doctorNotes}</li>}
                      {selectedRecord.medicines?.map((m, idx) => (
                        <li key={idx}>
                          {m.name} {m.strength || ''} – {m.dosage_frequency || '1-0-1'} for{' '}
                          {m.duration_days || 3} days (Qty: {m.prescribed_quantity || 1})
                        </li>
                      ))}
                      {selectedRecord.selectedTests?.length > 0 && (
                        <li>Lab: {selectedRecord.selectedTests.join(', ')}</li>
                      )}
                      <li>Review if symptoms persist.</li>
                    </ul>
                  </div>
                </div>
              </div>
            </div>

            <div className="opd-footer">
              <div className="opd-doctor-block">
                <div className="opd-doc-name">
                  Dr. {String(selectedRecord.doctorName || '').replace(/^Dr\.?\s+/i, '')}
                </div>
                <div className="opd-doc-title">Medical Officer</div>
                <div className="opd-doc-facility">IIT Ropar Medical Centre</div>
                <div className="opd-doc-datetime">
                  Date: {selectedRecord.visitTime ? formatDate(selectedRecord.visitTime) : '-'}
                  {selectedRecord.appointmentTime ? `    Time: ${selectedRecord.appointmentTime}` : ''}
                </div>
              </div>
            </div>
          </div>

          <div className="opd-slip-actions">
            <Button onClick={() => setSelectedRecord(null)}>Done</Button>
          </div>
        </Modal>
      )}
    </div>
  );
}