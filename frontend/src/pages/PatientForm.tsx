import { useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { useCreatePatient } from "../api/hooks";
import type { Patient, PatientInput, Sex } from "../api/types";
import { ErrorAlert, Field } from "../components/ui";

const EMPTY: PatientInput = { first_name: "", last_name: "", date_of_birth: "", sex: "unknown", phone: "", email: "" };

/** Registers a patient. On a duplicate (409) offers to use the existing record. */
export function PatientForm({
  onCreated,
  onUseExisting,
}: {
  onCreated: (p: Patient) => void;
  onUseExisting?: (patientId: string) => void;
}) {
  const create = useCreatePatient();
  const [form, setForm] = useState<PatientInput>(EMPTY);
  const errors = create.error instanceof ApiError ? create.error.fieldErrors() : {};
  const duplicateId =
    create.error instanceof ApiError && create.error.status === 409
      ? String(create.error.details["existing_patient_id"] ?? "")
      : "";

  const set = (k: keyof PatientInput) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate(
      { ...form, phone: form.phone || null, email: form.email || null },
      {
        onSuccess: (p) => {
          setForm(EMPTY);
          onCreated(p);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="stack" aria-label="Register patient">
      <ErrorAlert error={create.error} />
      {duplicateId && onUseExisting && (
        <div>
          <button type="button" onClick={() => onUseExisting(duplicateId)}>
            Use the existing patient record
          </button>
        </div>
      )}
      <div className="form-grid">
        <Field label="First name" error={errors["first_name"]}>
          <input value={form.first_name} onChange={set("first_name")} required />
        </Field>
        <Field label="Last name" error={errors["last_name"]}>
          <input value={form.last_name} onChange={set("last_name")} required />
        </Field>
        <Field label="Date of birth" error={errors["date_of_birth"]}>
          <input type="date" value={form.date_of_birth} onChange={set("date_of_birth")} required />
        </Field>
        <Field label="Sex" error={errors["sex"]}>
          <select value={form.sex} onChange={(e) => setForm((f) => ({ ...f, sex: e.target.value as Sex }))}>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="other">Other</option>
            <option value="unknown">Unknown</option>
          </select>
        </Field>
        <Field label="Mobile phone" error={errors["phone"]}>
          <input type="tel" value={form.phone ?? ""} onChange={set("phone")} placeholder="+1 202-555-0100" />
        </Field>
        <Field label="Email" error={errors["email"]}>
          <input type="email" value={form.email ?? ""} onChange={set("email")} />
        </Field>
      </div>
      <div>
        <button type="submit" className="primary" disabled={create.isPending}>
          {create.isPending ? "Registering…" : "Register patient"}
        </button>
      </div>
    </form>
  );
}
