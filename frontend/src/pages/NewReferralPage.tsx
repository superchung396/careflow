import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ApiError } from "../api/client";
import { useCreateReferral, usePatient, usePatients, useSpecialties } from "../api/hooks";
import type { Priority } from "../api/types";
import { ErrorAlert, Field } from "../components/ui";
import { formatDate } from "../lib/format";
import { PatientForm } from "./PatientForm";

export function NewReferralPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [patientId, setPatientId] = useState(params.get("patient") ?? "");
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [registering, setRegistering] = useState(false);
  const specialties = useSpecialties();
  const create = useCreateReferral();
  const { data: selected } = usePatient(patientId);
  const results = usePatients({ q: debounced, page_size: 8 }, debounced.length >= 2 && !patientId);

  const [form, setForm] = useState({
    specialty: "",
    priority: "routine" as Priority,
    reason: "",
    referring_provider_name: "",
    referring_provider_email: "",
    referring_organization: "",
  });
  const errors = create.error instanceof ApiError ? create.error.fieldErrors() : {};

  useEffect(() => {
    const t = setTimeout(() => setDebounced(search.trim()), 250);
    return () => clearTimeout(t);
  }, [search]);

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate(
      {
        patient_id: patientId,
        specialty: form.specialty || specialties.data?.[0] || "",
        priority: form.priority,
        reason: form.reason,
        referring_provider_name: form.referring_provider_name,
        referring_provider_email: form.referring_provider_email || null,
        referring_organization: form.referring_organization || null,
      },
      { onSuccess: (r) => navigate(`/referrals/${r.id}`) },
    );
  }

  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  return (
    <>
      <div className="page-header">
        <div>
          <div className="muted small">
            <Link to="/referrals">Referrals</Link> / New
          </div>
          <h1>New referral</h1>
          <p>Record an incoming specialist referral. The SLA clock starts now.</p>
        </div>
      </div>

      <div className="stack">
        <section className="card" aria-labelledby="step-patient">
          <h2 id="step-patient">1. Patient</h2>
          {patientId && selected ? (
            <div className="row" style={{ justifyContent: "space-between" }}>
              <div data-testid="selected-patient">
                <strong>
                  {selected.last_name}, {selected.first_name}
                </strong>{" "}
                <span className="muted">
                  {selected.mrn} · DOB {formatDate(selected.date_of_birth)}
                </span>
              </div>
              <button type="button" onClick={() => setPatientId("")}>
                Change
              </button>
            </div>
          ) : registering ? (
            <>
              <PatientForm
                onCreated={(p) => {
                  setPatientId(p.id);
                  setRegistering(false);
                }}
                onUseExisting={(id) => {
                  setPatientId(id);
                  setRegistering(false);
                }}
              />
              <button type="button" className="link" onClick={() => setRegistering(false)}>
                Search existing patients instead
              </button>
            </>
          ) : (
            <div className="stack" style={{ gap: ".5rem" }}>
              <input
                type="search"
                aria-label="Find patient"
                placeholder="Search by name or MRN (min. 2 characters)"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              {results.data && results.data.items.length > 0 && (
                <ul style={{ listStyle: "none", margin: 0, padding: 0 }} aria-label="Matching patients">
                  {results.data.items.map((p) => (
                    <li key={p.id}>
                      <button type="button" className="link" onClick={() => setPatientId(p.id)}>
                        {p.last_name}, {p.first_name}
                      </button>{" "}
                      <span className="muted small">
                        {p.mrn} · DOB {formatDate(p.date_of_birth)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {results.data && results.data.items.length === 0 && debounced.length >= 2 && (
                <span className="muted">No matching patients.</span>
              )}
              <div>
                <button type="button" onClick={() => setRegistering(true)}>
                  Register a new patient
                </button>
              </div>
            </div>
          )}
        </section>

        <form className="card stack" onSubmit={submit} aria-labelledby="step-referral">
          <h2 id="step-referral">2. Referral</h2>
          <ErrorAlert error={create.error} />
          <div className="form-grid">
            <Field label="Specialty" error={errors["specialty"]}>
              <select value={form.specialty || specialties.data?.[0] || ""} onChange={set("specialty")}>
                {specialties.data?.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Priority" error={errors["priority"]}>
              <select value={form.priority} onChange={set("priority")}>
                <option value="routine">Routine — schedule within 14 days</option>
                <option value="urgent">Urgent — within 72 hours</option>
                <option value="emergent">Emergent — within 24 hours</option>
              </select>
            </Field>
            <Field label="Reason for referral" error={errors["reason"]} className="span-all">
              <textarea value={form.reason} onChange={set("reason")} required minLength={5} />
            </Field>
            <Field label="Referring provider" error={errors["referring_provider_name"]}>
              <input value={form.referring_provider_name} onChange={set("referring_provider_name")} required />
            </Field>
            <Field label="Provider email" error={errors["referring_provider_email"]}>
              <input type="email" value={form.referring_provider_email} onChange={set("referring_provider_email")} />
            </Field>
            <Field label="Organization" error={errors["referring_organization"]}>
              <input value={form.referring_organization} onChange={set("referring_organization")} />
            </Field>
          </div>
          <div>
            <button type="submit" className="primary" disabled={!patientId || create.isPending}>
              {create.isPending ? "Creating…" : "Create referral"}
            </button>
            {!patientId && <span className="muted small"> Select a patient first.</span>}
          </div>
        </form>
      </div>
    </>
  );
}
