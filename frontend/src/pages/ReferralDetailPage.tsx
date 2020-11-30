import { useState } from "react";
import { Link, useParams } from "react-router";

import { api, ApiError } from "../api/client";
import { useReferral } from "../api/hooks";
import type { UserAction } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert, PriorityBadge, SlaBadge, Spinner, StatusBadge } from "../components/ui";
import { age, formatDate, formatDateTime } from "../lib/format";
import { AssignClinician } from "./referral/AssignClinician";
import { BookingDialog } from "./referral/BookingDialog";
import { AppointmentsSection, TasksSection, TimelineSection } from "./referral/Sections";
import { TransitionDialog } from "./referral/TransitionDialog";

const ACTION_LABEL: Record<UserAction, string> = {
  triage: "Triage",
  complete: "Complete",
  decline: "Decline",
  cancel: "Cancel referral",
};

export function ReferralDetailPage() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const { data: r, isLoading, error } = useReferral(id);
  const [action, setAction] = useState<UserAction | null>(null);
  const [booking, setBooking] = useState(false);
  const [exportError, setExportError] = useState<unknown>(null);

  if (isLoading) return <Spinner />;
  if (error instanceof ApiError && error.status === 404) {
    return (
      <div className="alert error" role="alert">
        Referral not found. <Link to="/referrals">Back to worklist</Link>
      </div>
    );
  }
  if (!r) return <ErrorAlert error={error} />;

  async function exportFhir() {
    setExportError(null);
    try {
      const resource = await api.get<unknown>(`/api/v1/fhir/ServiceRequest/${r!.id}`);
      const blob = new Blob([JSON.stringify(resource, null, 2)], { type: "application/fhir+json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${r!.reference}.servicerequest.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err);
    }
  }

  const canBook = r.status === "triaged" && can("appointment:book");

  return (
    <>
      <div className="page-header">
        <div>
          <div className="muted small">
            <Link to="/referrals">Referrals</Link> / {r.reference}
          </div>
          <h1>
            {r.reference} · {r.specialty}
          </h1>
          <div className="row">
            <StatusBadge status={r.status} />
            <PriorityBadge priority={r.priority} />
            <SlaBadge state={r.sla.state} remaining={r.sla.remaining_seconds} />
          </div>
        </div>
        <div className="row">
          {canBook && (
            <button type="button" className="primary" onClick={() => setBooking(true)}>
              Book appointment
            </button>
          )}
          {r.available_actions.map((a) => (
            <button
              key={a}
              type="button"
              className={a === "decline" || a === "cancel" ? "danger" : a === "triage" || a === "complete" ? "primary" : ""}
              onClick={() => setAction(a)}
            >
              {ACTION_LABEL[a]}
            </button>
          ))}
          <button type="button" onClick={exportFhir} title="Download HL7 FHIR R4 ServiceRequest">
            Export FHIR
          </button>
        </div>
      </div>
      <ErrorAlert error={exportError} />

      <div className="detail-layout">
        <div className="stack">
          <section className="card" aria-labelledby="details">
            <h2 id="details">Referral</h2>
            <p style={{ whiteSpace: "pre-wrap", marginTop: 0 }}>{r.reason}</p>
            <dl className="facts">
              <dt>Referring provider</dt>
              <dd>
                {r.referring_provider_name}
                {r.referring_organization && ` · ${r.referring_organization}`}
                {r.referring_provider_email && <div className="muted small">{r.referring_provider_email}</div>}
              </dd>
              <dt>Assigned clinician</dt>
              <dd>
                <AssignClinician key={r.version} referral={r} />
              </dd>
              {r.triage_notes && (
                <>
                  <dt>Triage notes</dt>
                  <dd style={{ whiteSpace: "pre-wrap" }}>{r.triage_notes}</dd>
                </>
              )}
              {r.closed_reason && (
                <>
                  <dt>Closure reason</dt>
                  <dd>{r.closed_reason}</dd>
                </>
              )}
            </dl>
          </section>
          <AppointmentsSection referral={r} />
          <TasksSection referral={r} />
          <TimelineSection referral={r} />
        </div>

        <aside className="stack">
          <section className="card" aria-labelledby="patient">
            <h2 id="patient">Patient</h2>
            <p style={{ margin: 0 }}>
              <Link to={`/patients/${r.patient.id}`}>
                {r.patient.last_name}, {r.patient.first_name}
              </Link>
            </p>
            <p className="muted small" style={{ margin: 0 }}>
              {r.patient.mrn} · DOB {formatDate(r.patient.date_of_birth)} ({age(r.patient.date_of_birth)}y)
            </p>
          </section>
          <section className="card" aria-labelledby="milestones">
            <h2 id="milestones">Milestones</h2>
            <dl className="facts">
              <dt>Received</dt>
              <dd>{formatDateTime(r.received_at)}</dd>
              <dt>SLA due</dt>
              <dd>{formatDateTime(r.sla.due_at)}</dd>
              <dt>Triaged</dt>
              <dd>{formatDateTime(r.triaged_at)}</dd>
              <dt>First booked</dt>
              <dd>{formatDateTime(r.first_scheduled_at)}</dd>
              <dt>Completed</dt>
              <dd>{formatDateTime(r.completed_at)}</dd>
              {r.closed_at && (
                <>
                  <dt>Closed</dt>
                  <dd>{formatDateTime(r.closed_at)}</dd>
                </>
              )}
            </dl>
          </section>
        </aside>
      </div>

      {action && <TransitionDialog referral={r} action={action} onClose={() => setAction(null)} />}
      {booking && <BookingDialog referral={r} open={booking} onClose={() => setBooking(false)} />}
    </>
  );
}
