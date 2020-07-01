// Types mirroring the backend Pydantic schemas (see backend/app/schemas).

export type Role = "admin" | "coordinator" | "clinician";
export type ReferralStatus =
  | "received"
  | "triaged"
  | "scheduled"
  | "completed"
  | "declined"
  | "cancelled";
export type Priority = "routine" | "urgent" | "emergent";
export type SlaState = "on_track" | "at_risk" | "breached" | "met" | "not_applicable";
export type UserAction = "triage" | "complete" | "decline" | "cancel";
export type AppointmentStatus = "booked" | "attended" | "no_show" | "cancelled";
export type TaskStatus = "open" | "done" | "cancelled";
export type Sex = "male" | "female" | "other" | "unknown";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  specialty: string | null;
  is_active: boolean;
  created_at: string;
}

export interface UserSummary {
  id: string;
  full_name: string;
  role: Role;
  specialty: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  permissions: string[];
}

export interface MeResponse {
  user: User;
  permissions: string[];
}

export interface Patient {
  id: string;
  mrn: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
  sex: Sex;
  phone: string | null;
  email: string | null;
  preferred_language: string;
  created_at: string;
  updated_at: string;
}

export interface PatientSummary {
  id: string;
  mrn: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;
}

export interface PatientInput {
  first_name: string;
  last_name: string;
  date_of_birth: string;
  sex: Sex;
  phone?: string | null;
  email?: string | null;
  preferred_language?: string;
}

export interface Sla {
  state: SlaState;
  due_at: string;
  remaining_seconds: number | null;
}

export interface ReferralEvent {
  id: number;
  kind: string;
  from_status: string | null;
  to_status: string | null;
  note: string | null;
  created_at: string;
  actor: UserSummary | null;
}

export interface Appointment {
  id: string;
  referral_id: string;
  clinician: UserSummary;
  starts_at: string;
  ends_at: string;
  location: string;
  status: AppointmentStatus;
  outcome_note: string | null;
  created_at: string;
}

export interface CalendarEntry extends Appointment {
  referral_reference: string;
  patient_name: string;
}

export interface Task {
  id: string;
  referral_id: string;
  title: string;
  description: string | null;
  assignee: UserSummary | null;
  due_at: string | null;
  status: TaskStatus;
  completed_at: string | null;
  created_at: string;
  overdue: boolean;
}

export interface TaskWithReferral extends Task {
  referral_reference: string;
  patient_name: string;
}

export interface Referral {
  id: string;
  reference: string;
  status: ReferralStatus;
  priority: Priority;
  specialty: string;
  reason: string;
  triage_notes: string | null;
  referring_provider_name: string;
  referring_provider_email: string | null;
  referring_organization: string | null;
  patient: PatientSummary;
  assigned_clinician: UserSummary | null;
  received_at: string;
  triaged_at: string | null;
  first_scheduled_at: string | null;
  completed_at: string | null;
  closed_at: string | null;
  closed_reason: string | null;
  created_at: string;
  updated_at: string;
  version: number;
  sla: Sla;
  available_actions: UserAction[];
}

export interface ReferralDetail extends Referral {
  events: ReferralEvent[];
  appointments: Appointment[];
  tasks: Task[];
}

export interface ReferralInput {
  patient_id: string;
  specialty: string;
  priority: Priority;
  reason: string;
  referring_provider_name: string;
  referring_provider_email?: string | null;
  referring_organization?: string | null;
  received_at?: string | null;
}

export interface TransitionInput {
  action: UserAction;
  note?: string | null;
  reason?: string | null;
  priority?: Priority | null;
  assigned_clinician_id?: string | null;
  expected_version?: number;
}

export interface BookingInput {
  clinician_id: string;
  starts_at: string;
  duration_minutes: number;
  location: string;
  expected_version?: number;
}

export interface Dashboard {
  generated_at: string;
  by_status: Partial<Record<ReferralStatus, number>>;
  open_by_priority: Partial<Record<Priority, number>>;
  open_by_specialty: Record<string, number>;
  sla: {
    breached_open: number;
    at_risk: number;
    scheduled_last_30d: number;
    met_rate_last_30d: number | null;
    median_hours_to_schedule: number | null;
    p90_hours_to_schedule: number | null;
  };
  overdue_tasks: number;
  intake_last_14d: { day: string; count: number }[];
  notifications_pending: number;
  notifications_dead: number;
}

export interface AuditEntry {
  id: number;
  actor_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
}

export interface AuditPage {
  items: AuditEntry[];
  next_before_id: number | null;
}

export interface Notification {
  id: string;
  referral_id: string | null;
  event: string;
  channel: "email" | "sms";
  recipient: string;
  subject: string | null;
  body: string;
  status: "pending" | "sent" | "dead";
  attempts: number;
  next_attempt_at: string;
  last_error: string | null;
  sent_at: string | null;
  provider_message_id: string | null;
  created_at: string;
}
