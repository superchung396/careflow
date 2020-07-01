import { useEffect, useRef, type ReactNode } from "react";

import { ApiError } from "../api/client";
import type { Priority, ReferralStatus, SlaState } from "../api/types";
import { slaLabel, titleCase } from "../lib/format";

const STATUS_TONE: Record<ReferralStatus, string> = {
  received: "info",
  triaged: "primary",
  scheduled: "warn",
  completed: "ok",
  declined: "",
  cancelled: "",
};

export function StatusBadge({ status }: { status: ReferralStatus }) {
  return <span className={`badge ${STATUS_TONE[status]}`}>{titleCase(status)}</span>;
}

const PRIORITY_TONE: Record<Priority, string> = { routine: "", urgent: "warn", emergent: "danger" };

export function PriorityBadge({ priority }: { priority: Priority }) {
  return <span className={`badge ${PRIORITY_TONE[priority]}`}>{titleCase(priority)}</span>;
}

const SLA_TONE: Record<SlaState, string> = {
  on_track: "ok",
  at_risk: "warn",
  breached: "danger",
  met: "ok",
  not_applicable: "",
};

export function SlaBadge({ state, remaining }: { state: SlaState; remaining: number | null }) {
  return (
    <span className={`badge ${SLA_TONE[state]}`} title={`SLA: ${titleCase(state)}`}>
      {slaLabel(state, remaining)}
    </span>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="row muted">
      <span className="spinner" aria-hidden="true" /> {label}…
    </span>
  );
}

export function ErrorAlert({ error }: { error: unknown }) {
  if (!error) return null;
  const message =
    error instanceof ApiError ? error.message : error instanceof Error ? error.message : "Something went wrong";
  return (
    <div role="alert" className="alert error">
      {message}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (p: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <nav className="row" aria-label="Pagination" style={{ justifyContent: "space-between", marginTop: ".75rem" }}>
      <span className="muted small">
        {total === 0 ? "No results" : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total}`}
      </span>
      <span className="row">
        <button type="button" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </button>
        <span className="small muted">
          Page {page} / {pages}
        </span>
        <button type="button" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </button>
      </span>
    </nav>
  );
}

/** Accessible modal built on the native <dialog> element. */
export function Dialog({
  open,
  title,
  onClose,
  children,
  actions,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  actions: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      if (typeof el.showModal === "function") el.showModal();
      else el.setAttribute("open", "");
    } else if (!open && el.open) {
      if (typeof el.close === "function") el.close();
      else el.removeAttribute("open");
    }
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="dialog-title" onCancel={onClose}>
      {open && (
        <>
          <div className="dialog-body">
            <h2 id="dialog-title">{title}</h2>
            {children}
          </div>
          <div className="dialog-actions">{actions}</div>
        </>
      )}
    </dialog>
  );
}

export function Field({
  label,
  error,
  children,
  className,
}: {
  label: string;
  error?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={className}>
      {label}
      {children}
      {error && <span className="field-error">{error}</span>}
    </label>
  );
}
