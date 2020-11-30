import { useState } from "react";
import { Link, useParams } from "react-router";

import { usePatient, useReferrals } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Empty, ErrorAlert, PriorityBadge, SlaBadge, Spinner, StatusBadge } from "../components/ui";
import { age, formatDate, formatDateTime, titleCase } from "../lib/format";
import { ContactDetailsForm } from "./ContactDetailsForm";

export function PatientDetailPage() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const patient = usePatient(id);
  const referrals = useReferrals({ patient_id: id, sort: "received_desc", page_size: 50 });
  const [editing, setEditing] = useState(false);

  if (patient.isLoading) return <Spinner />;
  if (!patient.data) return <ErrorAlert error={patient.error} />;
  const p = patient.data;

  return (
    <>
      <div className="page-header">
        <div>
          <div className="muted small">
            <Link to="/patients">Patients</Link> / {p.mrn}
          </div>
          <h1>
            {p.last_name}, {p.first_name}
          </h1>
          <p>
            {p.mrn} · {titleCase(p.sex)} · {age(p.date_of_birth)} years
          </p>
        </div>
        {can("referral:create") && (
          <Link className="button primary" to={`/referrals/new?patient=${p.id}`}>
            New referral for patient
          </Link>
        )}
      </div>
      <div className="detail-layout">
        <section className="card" aria-labelledby="pt-referrals">
          <h2 id="pt-referrals">Referrals</h2>
          <ErrorAlert error={referrals.error} />
          {referrals.data && referrals.data.items.length === 0 && <Empty>No referrals for this patient.</Empty>}
          {referrals.data && referrals.data.items.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>Reference</th>
                  <th>Specialty</th>
                  <th>Priority</th>
                  <th>Status</th>
                  <th>SLA</th>
                  <th>Received</th>
                </tr>
              </thead>
              <tbody>
                {referrals.data.items.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <Link to={`/referrals/${r.id}`}>{r.reference}</Link>
                    </td>
                    <td>{r.specialty}</td>
                    <td>
                      <PriorityBadge priority={r.priority} />
                    </td>
                    <td>
                      <StatusBadge status={r.status} />
                    </td>
                    <td>
                      <SlaBadge state={r.sla.state} remaining={r.sla.remaining_seconds} />
                    </td>
                    <td className="nowrap">{formatDateTime(r.received_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
        <section className="card" aria-labelledby="demographics">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2 id="demographics">Demographics</h2>
            {can("patient:write") && !editing && (
              <button type="button" className="link" onClick={() => setEditing(true)}>
                Edit contact details
              </button>
            )}
          </div>
          {editing ? (
            <ContactDetailsForm patient={p} onDone={() => setEditing(false)} />
          ) : (
          <dl className="facts">
            <dt>Date of birth</dt>
            <dd>{formatDate(p.date_of_birth)}</dd>
            <dt>Phone</dt>
            <dd>{p.phone ?? "—"}</dd>
            <dt>Email</dt>
            <dd>{p.email ?? "—"}</dd>
            <dt>Language</dt>
            <dd>{p.preferred_language}</dd>
            <dt>Registered</dt>
            <dd>{formatDateTime(p.created_at)}</dd>
          </dl>
          )}
        </section>
      </div>
    </>
  );
}
