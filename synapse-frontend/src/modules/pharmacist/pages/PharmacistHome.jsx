import { useState, useEffect } from 'react';
import { useAsync } from '../../../core/hooks/useAsync';
import { AsyncView, Section } from '../../../core/ui';
import CurrentQueue from '../components/CurrentQueue';
import MedicinesModal from '../components/MedicinesModal';
import { getCurrentQueue } from '../services/pharmacistService';

export default function PharmacistHome() {
  const queue = useAsync(getCurrentQueue);
  const [selected, setSelected] = useState(null); // queue entry whose medicines modal is open
  const [completedIds, setCompletedIds] = useState(() => new Set());
  const [currentDateTime, setCurrentDateTime] = useState(new Date());

  useEffect(() => {
    const timer = setInterval(() => setCurrentDateTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const handleMedicineGiven = (id) => {
    setCompletedIds((prev) => new Set([...prev, id]));
    queue.reload();
  };

  const visibleEntries = (queue.data ?? []).filter((entry) => !completedIds.has(entry.id));

  return (
    <div className="pharmacist-page">
      <Section
        title="Current Queue"
        className="section--first"
        action={
          <div className="queue-date-badge">
            <span>
              {currentDateTime.toLocaleDateString('en-IN', {
                weekday: 'long',
                day: 'numeric',
                month: 'short',
                year: 'numeric',
              })}
              {' '}
              • {currentDateTime.toLocaleTimeString('en-IN', {
                hour: '2-digit',
                minute: '2-digit',
              })}
            </span>
          </div>
        }
      >
        <div className="card queue-card">
          <AsyncView loading={queue.loading} error={queue.error} onRetry={queue.reload}>
            <CurrentQueue
              entries={visibleEntries}
              onGiveMedicine={setSelected}
              completedIds={completedIds}
            />
          </AsyncView>
        </div>
      </Section>

      {selected && (
        <MedicinesModal
          entry={selected}
          onClose={() => setSelected(null)}
          onGiven={handleMedicineGiven}
        />
      )}
    </div>
  );
}
