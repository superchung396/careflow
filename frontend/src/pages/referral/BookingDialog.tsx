import { useState } from "react";

import { useBookAppointment, useDirectory, useLocations } from "../../api/hooks";
import type { ReferralDetail } from "../../api/types";
import { Dialog, ErrorAlert, Field } from "../../components/ui";
import { isoToLocalInput, localInputToIso, nextHalfHour } from "../../lib/format";

export function BookingDialog({
  referral,
  open,
  onClose,
}: {
  referral: ReferralDetail;
  open: boolean;
  onClose: () => void;
}) {
  const mutation = useBookAppointment(referral.id);
  const clinicians = useDirectory({ role: "clinician", specialty: referral.specialty }, open);
  const locations = useLocations();
  const [clinicianId, setClinicianId] = useState(referral.assigned_clinician?.id ?? "");
  const [startsAt, setStartsAt] = useState(() => isoToLocalInput(nextHalfHour()));
  const [duration, setDuration] = useState(30);
  const [location, setLocation] = useState("");

  const chosenClinician = clinicianId || clinicians.data?.[0]?.id || "";
  const chosenLocation = location || locations.data?.[0] || "";

  function close() {
    mutation.reset();
    onClose();
  }

  function submit() {
    mutation.mutate(
      {
        clinician_id: chosenClinician,
        starts_at: localInputToIso(startsAt),
        duration_minutes: duration,
        location: chosenLocation,
        expected_version: referral.version,
      },
      { onSuccess: close },
    );
  }

  return (
    <Dialog
      open={open}
      title={`Book appointment — ${referral.reference}`}
      onClose={close}
      actions={
        <>
          <button type="button" onClick={close}>
            Back
          </button>
          <button
            type="button"
            className="primary"
            onClick={submit}
            disabled={mutation.isPending || !chosenClinician || !startsAt}
          >
            {mutation.isPending ? "Booking…" : "Book"}
          </button>
        </>
      }
    >
      <div className="stack">
        <ErrorAlert error={mutation.error} />
        <div className="form-grid">
          <Field label="Clinician">
            <select value={chosenClinician} onChange={(e) => setClinicianId(e.target.value)}>
              {clinicians.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.full_name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Start">
            <input type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} required />
          </Field>
          <Field label="Duration">
            <select value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
              {[15, 30, 45, 60, 90].map((m) => (
                <option key={m} value={m}>
                  {m} minutes
                </option>
              ))}
            </select>
          </Field>
          <Field label="Location">
            <select value={chosenLocation} onChange={(e) => setLocation(e.target.value)}>
              {locations.data?.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <p className="muted small">
          The patient receives an SMS confirmation. Overlapping bookings for the clinician are rejected.
        </p>
      </div>
    </Dialog>
  );
}
