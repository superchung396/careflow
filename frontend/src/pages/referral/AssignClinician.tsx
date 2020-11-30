import { useState } from "react";

import { useAssignClinician, useDirectory } from "../../api/hooks";
import type { ReferralDetail } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { ErrorAlert } from "../../components/ui";

const CLOSED = ["completed", "declined", "cancelled"];

/** Shows the assigned clinician; coordinators can reassign within the specialty. */
export function AssignClinician({ referral }: { referral: ReferralDetail }) {
  const { can } = useAuth();
  const [editing, setEditing] = useState(false);
  const [choice, setChoice] = useState(referral.assigned_clinician?.id ?? "");
  const assign = useAssignClinician(referral.id);
  const clinicians = useDirectory({ role: "clinician", specialty: referral.specialty }, editing);
  const editable = can("referral:triage") && !CLOSED.includes(referral.status);

  if (!editing) {
    return (
      <span className="row">
        {referral.assigned_clinician?.full_name ?? <span className="muted">Unassigned</span>}
        {editable && (
          <button type="button" className="link" onClick={() => setEditing(true)}>
            Change
          </button>
        )}
      </span>
    );
  }
  return (
    <div className="stack" style={{ gap: ".35rem" }}>
      <ErrorAlert error={assign.error} />
      <span className="row">
        <select aria-label="Assigned clinician" value={choice} onChange={(e) => setChoice(e.target.value)}>
          <option value="">Unassigned</option>
          {clinicians.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.full_name}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="primary"
          disabled={assign.isPending}
          onClick={() =>
            assign.mutate(
              { assigned_clinician_id: choice || null, expected_version: referral.version },
              { onSuccess: () => setEditing(false) },
            )
          }
        >
          Save
        </button>
        <button type="button" onClick={() => setEditing(false)}>
          Cancel
        </button>
      </span>
    </div>
  );
}
