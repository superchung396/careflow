import type { ReferralDetail } from "../api/types";

export function referralFixture(overrides: Partial<ReferralDetail> = {}): ReferralDetail {
  return {
    id: "r-1",
    reference: "REF-1042",
    status: "received",
    priority: "urgent",
    specialty: "Cardiology",
    reason: "Exertional chest pain (synthetic case).",
    triage_notes: null,
    referring_provider_name: "Dr. Morgan Lee",
    referring_provider_email: "referrals@lakeside.example.org",
    referring_organization: "Lakeside Family Practice",
    patient: { id: "p-1", mrn: "CF100123", first_name: "Avery", last_name: "Ashdown", date_of_birth: "1980-04-12" },
    assigned_clinician: null,
    received_at: "2026-12-01T14:00:00Z",
    triaged_at: null,
    first_scheduled_at: null,
    completed_at: null,
    closed_at: null,
    closed_reason: null,
    created_at: "2026-12-01T14:00:00Z",
    updated_at: "2026-12-01T14:00:00Z",
    version: 3,
    sla: { state: "at_risk", due_at: "2026-12-04T14:00:00Z", remaining_seconds: 3600 * 5 },
    available_actions: ["triage", "decline", "cancel"],
    events: [
      { id: 1, kind: "created", from_status: null, to_status: "received", note: null, created_at: "2026-12-01T14:00:00Z", actor: null },
    ],
    appointments: [],
    tasks: [],
    ...overrides,
  };
}
