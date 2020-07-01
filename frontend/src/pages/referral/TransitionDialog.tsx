import { useState } from "react";

import { ApiError } from "../../api/client";
import { useDirectory, useTransition } from "../../api/hooks";
import type { Priority, ReferralDetail, UserAction } from "../../api/types";
import { Dialog, ErrorAlert, Field } from "../../components/ui";

const TITLES: Record<UserAction, string> = {
  triage: "Triage referral",
  decline: "Decline referral",
  cancel: "Cancel referral",
  complete: "Complete referral",
};

export function TransitionDialog({
  referral,
  action,
  onClose,
}: {
  referral: ReferralDetail;
  action: UserAction | null;
  onClose: () => void;
}) {
  const mutation = useTransition(referral.id);
  const clinicians = useDirectory({ role: "clinician", specialty: referral.specialty }, action === "triage");
  const [priority, setPriority] = useState<Priority>(referral.priority);
  const [clinicianId, setClinicianId] = useState(referral.assigned_clinician?.id ?? "");
  const [note, setNote] = useState("");
  const [reason, setReason] = useState("");

  const needsReason = action === "decline" || action === "cancel";
  const fieldErrors = mutation.error instanceof ApiError ? mutation.error.fieldErrors() : {};

  function close() {
    mutation.reset();
    setNote("");
    setReason("");
    onClose();
  }

  function submit() {
    if (!action) return;
    mutation.mutate(
      {
        action,
        note: note.trim() || null,
        reason: needsReason ? reason.trim() : null,
        priority: action === "triage" && priority !== referral.priority ? priority : null,
        assigned_clinician_id: action === "triage" && clinicianId ? clinicianId : null,
        expected_version: referral.version,
      },
      { onSuccess: close },
    );
  }

  return (
    <Dialog
      open={action !== null}
      title={action ? TITLES[action] : ""}
      onClose={close}
      actions={
        <>
          <button type="button" onClick={close}>
            Back
          </button>
          <button
            type="button"
            className={needsReason ? "danger" : "primary"}
            disabled={mutation.isPending || (needsReason && reason.trim().length < 3)}
            onClick={submit}
          >
            {mutation.isPending ? "Saving…" : action ? TITLES[action].split(" ")[0] : ""}
          </button>
        </>
      }
    >
      <div className="stack">
        <ErrorAlert error={mutation.error} />
        {action === "triage" && (
          <div className="form-grid">
            <Field label="Priority">
              <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
                <option value="emergent">Emergent (24h)</option>
                <option value="urgent">Urgent (72h)</option>
                <option value="routine">Routine (14d)</option>
              </select>
            </Field>
            <Field label={`Clinician (${referral.specialty})`} error={fieldErrors["assigned_clinician_id"]}>
              <select value={clinicianId} onChange={(e) => setClinicianId(e.target.value)}>
                <option value="">Assign later</option>
                {clinicians.data?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        )}
        {needsReason && (
          <Field label="Reason (shared with the referring provider)" error={fieldErrors["reason"]}>
            <textarea value={reason} onChange={(e) => setReason(e.target.value)} required />
          </Field>
        )}
        <Field label={action === "triage" ? "Triage notes" : "Note (optional)"}>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        {action === "complete" && (
          <p className="muted small">The referring provider will be notified that the consultation is complete.</p>
        )}
      </div>
    </Dialog>
  );
}
