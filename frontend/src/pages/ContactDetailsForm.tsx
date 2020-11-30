import { useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { useUpdatePatient } from "../api/hooks";
import type { Patient } from "../api/types";
import { ErrorAlert, Field } from "../components/ui";

/** Edit the fields that change most often: phone, email and language. */
export function ContactDetailsForm({ patient, onDone }: { patient: Patient; onDone: () => void }) {
  const update = useUpdatePatient(patient.id);
  const [phone, setPhone] = useState(patient.phone ?? "");
  const [email, setEmail] = useState(patient.email ?? "");
  const [language, setLanguage] = useState(patient.preferred_language);
  const errors = update.error instanceof ApiError ? update.error.fieldErrors() : {};

  function submit(e: FormEvent) {
    e.preventDefault();
    update.mutate(
      { phone: phone.trim() || null, email: email.trim() || null, preferred_language: language.trim() },
      { onSuccess: onDone },
    );
  }

  return (
    <form className="stack" onSubmit={submit} aria-label="Edit contact details">
      <ErrorAlert error={update.error} />
      <Field label="Mobile phone" error={errors["phone"]}>
        <input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
      </Field>
      <Field label="Email" error={errors["email"]}>
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field label="Preferred language (BCP 47)" error={errors["preferred_language"]}>
        <input value={language} onChange={(e) => setLanguage(e.target.value)} required minLength={2} />
      </Field>
      <div className="row">
        <button type="submit" className="primary" disabled={update.isPending}>
          Save
        </button>
        <button type="button" onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}
