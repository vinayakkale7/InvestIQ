"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

export function DashboardDialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const headingId = useId();
  useEffect(() => {
    const element = dialog.current;
    const trigger = document.activeElement;
    if (!element) return;
    element.showModal();
    element.querySelector<HTMLElement>("[data-initial-focus]")?.focus();
    return () => {
      element.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, []);

  return (
    <dialog ref={dialog} className="modal portfolio-dialog" aria-labelledby={headingId}
      onCancel={event => { event.preventDefault(); close(); }}>
      <div className="portfolio-dialog-head">
        <h2 id={headingId}>{title}</h2>
        <button type="button" className="iconbtn" aria-label="Close dialog" onClick={close}><X size={19} /></button>
      </div>
      {children}
    </dialog>
  );
}

