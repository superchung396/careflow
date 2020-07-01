import { useState, type FormEvent } from "react";

import {
  useAddNote,
  useAppointmentOutcome,
  useCancelAppointment,
  useCreateTask,
  useUpdateTask,
} from "../../api/hooks";
import type { Appointment, ReferralDetail } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Dialog, Empty, ErrorAlert, Field } from "../../components/ui";
import { formatDateTime, localInputToIso, titleCase } from "../../lib/format";

const APPT_TONE: Record<Appointment["status"], string> = {
  booked: "info",
  attended: "ok",
  no_show: "danger",
  cancelled: "",
};

export function AppointmentsSection({ referral }: { referral: ReferralDetail }) {
  const { user, can } = useAuth();
  const outcome = useAppointmentOutcome(referral.id);
  const cancel = useCancelAppointment(referral.id);
  const [cancelling, setCancelling] = useState<Appointment | null>(null);
  const [reason, setReason] = useState("");

  return (
    <section className="card" aria-labelledby="appointments">
      <h2 id="appointments">Appointments</h2>
      <ErrorAlert error={outcome.error ?? cancel.error} />
      {referral.appointments.length === 0 ? (
        <Empty>No appointments yet.</Empty>
      ) : (
        <table>
          <thead>
            <tr>
              <th>When</th>
              <th>Clinician</th>
              <th>Location</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {referral.appointments.map((a) => {
              const started = new Date(a.starts_at) <= new Date();
              const canRecord =
                a.status === "booked" &&
                can("appointment:outcome") &&
                (user?.role === "admin" || a.clinician.id === user?.id);
              return (
                <tr key={a.id}>
                  <td className="nowrap">{formatDateTime(a.starts_at)}</td>
                  <td>{a.clinician.full_name}</td>
                  <td>{a.location}</td>
                  <td>
                    <span className={`badge ${APPT_TONE[a.status]}`}>{titleCase(a.status)}</span>
                    {a.outcome_note && <div className="muted small">{a.outcome_note}</div>}
                  </td>
                  <td className="row" style={{ justifyContent: "flex-end" }}>
                    {canRecord && (
                      <>
                        <button
                          type="button"
                          disabled={!started || outcome.isPending}
                          title={started ? undefined : "Available once the appointment has started"}
                          onClick={() => outcome.mutate({ id: a.id, outcome: "attended" })}
                        >
                          Mark attended
                        </button>
                        <button
                          type="button"
                          className="danger"
                          disabled={!started || outcome.isPending}
                          onClick={() => outcome.mutate({ id: a.id, outcome: "no_show" })}
                        >
                          No-show
                        </button>
                      </>
                    )}
                    {a.status === "booked" && can("appointment:cancel") && (
                      <button type="button" className="danger" onClick={() => setCancelling(a)}>
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <Dialog
        open={cancelling !== null}
        title="Cancel appointment"
        onClose={() => setCancelling(null)}
        actions={
          <>
            <button type="button" onClick={() => setCancelling(null)}>
              Back
            </button>
            <button
              type="button"
              className="danger"
              disabled={reason.trim().length < 3 || cancel.isPending}
              onClick={() =>
                cancelling &&
                cancel.mutate(
                  { id: cancelling.id, reason: reason.trim() },
                  {
                    onSuccess: () => {
                      setCancelling(null);
                      setReason("");
                    },
                  },
                )
              }
            >
              Cancel appointment
            </button>
          </>
        }
      >
        <Field label="Reason">
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
        <p className="muted small">The referral returns to the triaged queue for rebooking.</p>
      </Dialog>
    </section>
  );
}

export function TasksSection({ referral }: { referral: ReferralDetail }) {
  const { user } = useAuth();
  const create = useCreateTask(referral.id);
  const update = useUpdateTask();
  const [title, setTitle] = useState("");
  const [due, setDue] = useState("");

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate(
      { title: title.trim(), assignee_id: user?.id ?? null, due_at: due ? localInputToIso(due) : null },
      {
        onSuccess: () => {
          setTitle("");
          setDue("");
        },
      },
    );
  }

  const closed = ["completed", "declined", "cancelled"].includes(referral.status);
  return (
    <section className="card" aria-labelledby="tasks">
      <h2 id="tasks">Tasks</h2>
      <ErrorAlert error={create.error ?? update.error} />
      {referral.tasks.length === 0 ? (
        <Empty>No tasks.</Empty>
      ) : (
        <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0, gap: ".5rem" }}>
          {referral.tasks.map((t) => (
            <li key={t.id} className="row" style={{ justifyContent: "space-between" }}>
              <label style={{ flexDirection: "row", alignItems: "center", fontWeight: 400 }}>
                <input
                  type="checkbox"
                  checked={t.status === "done"}
                  disabled={t.status === "cancelled" || update.isPending}
                  onChange={(e) => update.mutate({ id: t.id, status: e.target.checked ? "done" : "open" })}
                />
                <span style={{ textDecoration: t.status !== "open" ? "line-through" : undefined }}>{t.title}</span>
              </label>
              <span className="row small muted">
                {t.assignee?.full_name ?? "Unassigned"}
                {t.due_at && <span className={`badge ${t.overdue ? "danger" : ""}`}>due {formatDateTime(t.due_at)}</span>}
                {t.status === "cancelled" && <span className="badge">cancelled</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {!closed && (
        <form className="row" onSubmit={submit} style={{ marginTop: ".75rem" }}>
          <input
            aria-label="New task title"
            placeholder="Add a task…"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            style={{ flex: 1 }}
          />
          <input aria-label="Task due" type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} />
          <button type="submit" disabled={title.trim().length < 3 || create.isPending}>
            Add
          </button>
        </form>
      )}
    </section>
  );
}

const EVENT_LABEL: Record<string, string> = {
  created: "Referral received",
  triage: "Triaged",
  schedule: "Appointment booked",
  unschedule: "Returned to triage",
  attended: "Patient attended",
  complete: "Completed",
  decline: "Declined",
  cancel: "Cancelled",
  note: "Note",
  assigned: "Assignment changed",
  priority_changed: "Priority changed",
};

export function TimelineSection({ referral }: { referral: ReferralDetail }) {
  const addNote = useAddNote(referral.id);
  const [note, setNote] = useState("");

  return (
    <section className="card" aria-labelledby="timeline">
      <h2 id="timeline">Timeline</h2>
      <ol className="timeline">
        {referral.events.map((e) => (
          <li key={e.id}>
            <div>
              <strong>{EVENT_LABEL[e.kind] ?? titleCase(e.kind)}</strong>{" "}
              <span className="muted small">
                {formatDateTime(e.created_at)}
                {e.actor && ` · ${e.actor.full_name}`}
              </span>
            </div>
            {e.note && <div style={{ whiteSpace: "pre-wrap" }}>{e.note}</div>}
          </li>
        ))}
      </ol>
      <form
        className="stack"
        style={{ gap: ".5rem" }}
        onSubmit={(ev) => {
          ev.preventDefault();
          addNote.mutate(note.trim(), { onSuccess: () => setNote("") });
        }}
      >
        <ErrorAlert error={addNote.error} />
        <textarea aria-label="Add note" placeholder="Add a note to the timeline…" value={note} onChange={(e) => setNote(e.target.value)} />
        <div>
          <button type="submit" disabled={!note.trim() || addNote.isPending}>
            Add note
          </button>
        </div>
      </form>
    </section>
  );
}
