'use client';

import { useEffect, useRef, type ReactNode } from 'react';
import { X } from 'lucide-react';

export default function StudioDialog({
  title,
  description,
  icon,
  onClose,
  children,
}: {
  title: string;
  description: string;
  icon: ReactNode;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  const close = () => {
    dialog.current?.close();
    onClose();
  };

  return (
    <dialog
      ref={dialog}
      className="studio-dialog"
      aria-labelledby="studio-dialog-title"
      aria-describedby="studio-dialog-description"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <div className="dialog-content">
        <header className="dialog-heading">
          <span className="studio-icon">{icon}</span>
          <div>
            <h2 id="studio-dialog-title">{title}</h2>
            <p id="studio-dialog-description">{description}</p>
          </div>
          <button type="button" className="icon-button" onClick={close} aria-label={`Close ${title.toLowerCase()}`}>
            <X size={20} aria-hidden="true" />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
