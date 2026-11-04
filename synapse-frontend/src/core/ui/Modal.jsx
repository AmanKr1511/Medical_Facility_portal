import { useEffect, useId, useRef } from 'react';
import { Icon } from './icons';
import './ui.css';

/** Accessible dialog: Esc / overlay click / X closes; focus moves in and is restored on close. */
export default function Modal({ title, onClose, children, width }) {
  const titleId = useId();
  const closeRef = useRef(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    const previouslyFocused = document.activeElement;

    // Focus close button on mount only if nothing inside the modal has autofocus
    const timer = setTimeout(() => {
      const modalEl = closeRef.current?.closest('.modal');
      if (modalEl && !modalEl.contains(document.activeElement)) {
        closeRef.current?.focus();
      }
    }, 0);

    const onKey = (e) => {
      if (e.key === 'Escape') {
        onCloseRef.current?.();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      clearTimeout(timer);
      document.removeEventListener('keydown', onKey);
      previouslyFocused?.focus?.();
    };
  }, []); // Mount/unmount only - do NOT re-run on parent re-renders

  return (
    <div
      className="modal-overlay"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onCloseRef.current?.();
      }}
    >
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        style={{ width: width ?? 'min(580px, 100%)' }}
      >
        <button
          ref={closeRef}
          type="button"
          className="modal__close"
          onClick={() => onCloseRef.current?.()}
          aria-label="Close"
        >
          <Icon name="close" size={22} />
        </button>
        <h2 id={titleId} className="modal__title">
          {title}
        </h2>
        {children}
      </div>
    </div>
  );
}
