import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Query } from "./client";
import type {
  AuditPage,
  BookingInput,
  CalendarEntry,
  Dashboard,
  Notification,
  Page,
  Patient,
  PatientInput,
  Referral,
  ReferralDetail,
  ReferralEvent,
  ReferralInput,
  Task,
  TaskStatus,
  TaskWithReferral,
  TransitionInput,
  Role,
  User,
  UserSummary,
} from "./types";

export const keys = {
  dashboard: ["dashboard"] as const,
  referrals: (q: Query) => ["referrals", q] as const,
  referral: (id: string) => ["referral", id] as const,
  patients: (q: Query) => ["patients", q] as const,
  patient: (id: string) => ["patient", id] as const,
  tasks: (q: Query) => ["tasks", q] as const,
  directory: (q: Query) => ["directory", q] as const,
  audit: (q: Query) => ["audit", q] as const,
  notifications: (q: Query) => ["notifications", q] as const,
  calendar: (q: Query) => ["calendar", q] as const,
};

// ---- Queries ---------------------------------------------------------------

export const useDashboard = () =>
  useQuery({ queryKey: keys.dashboard, queryFn: ({ signal }) => api.get<Dashboard>("/api/v1/dashboard", undefined, signal) });

export const useReferrals = (q: Query) =>
  useQuery({
    queryKey: keys.referrals(q),
    queryFn: ({ signal }) => api.get<Page<Referral>>("/api/v1/referrals", q, signal),
    placeholderData: keepPreviousData,
  });

export const useReferral = (id: string) =>
  useQuery({
    queryKey: keys.referral(id),
    queryFn: ({ signal }) => api.get<ReferralDetail>(`/api/v1/referrals/${id}`, undefined, signal),
  });

export const useSpecialties = () =>
  useQuery({
    queryKey: ["specialties"],
    queryFn: () => api.get<string[]>("/api/v1/referrals/specialties"),
    staleTime: Infinity,
  });

export const useLocations = () =>
  useQuery({
    queryKey: ["locations"],
    queryFn: () => api.get<string[]>("/api/v1/appointments/locations"),
    staleTime: Infinity,
  });

export const usePatients = (q: Query, enabled = true) =>
  useQuery({
    queryKey: keys.patients(q),
    queryFn: ({ signal }) => api.get<Page<Patient>>("/api/v1/patients", q, signal),
    placeholderData: keepPreviousData,
    enabled,
  });

export const usePatient = (id: string, enabled = true) =>
  useQuery({
    queryKey: keys.patient(id),
    queryFn: ({ signal }) => api.get<Patient>(`/api/v1/patients/${id}`, undefined, signal),
    enabled: enabled && Boolean(id),
  });

export const useDirectory = (q: Query, enabled = true) =>
  useQuery({
    queryKey: keys.directory(q),
    queryFn: () => api.get<UserSummary[]>("/api/v1/users/directory", q),
    staleTime: 60_000,
    enabled,
  });

export const useTasks = (q: Query) =>
  useQuery({
    queryKey: keys.tasks(q),
    queryFn: ({ signal }) => api.get<Page<TaskWithReferral>>("/api/v1/tasks", q, signal),
    placeholderData: keepPreviousData,
  });

export const useAudit = (q: Query) =>
  useQuery({
    queryKey: keys.audit(q),
    queryFn: ({ signal }) => api.get<AuditPage>("/api/v1/audit", q, signal),
    placeholderData: keepPreviousData,
  });

export const useNotifications = (q: Query) =>
  useQuery({
    queryKey: keys.notifications(q),
    queryFn: ({ signal }) => api.get<Page<Notification>>("/api/v1/notifications", q, signal),
    placeholderData: keepPreviousData,
    refetchInterval: 5000,
  });

export const useCalendar = (q: Query) =>
  useQuery({
    queryKey: keys.calendar(q),
    queryFn: ({ signal }) => api.get<CalendarEntry[]>("/api/v1/appointments", q, signal),
  });

// ---- Mutations -------------------------------------------------------------

function useReferralMutation<V>(fn: (vars: V) => Promise<ReferralDetail>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (data) => {
      qc.setQueryData(keys.referral(data.id), data);
      void qc.invalidateQueries({ queryKey: ["referrals"] });
      void qc.invalidateQueries({ queryKey: keys.dashboard });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
}

export const useCreateReferral = () =>
  useReferralMutation((body: ReferralInput) => api.post<ReferralDetail>("/api/v1/referrals", body));

export const useTransition = (id: string) =>
  useReferralMutation((body: TransitionInput) =>
    api.post<ReferralDetail>(`/api/v1/referrals/${id}/transitions`, body),
  );

export const useAssignClinician = (id: string) =>
  useReferralMutation((body: { assigned_clinician_id: string | null; expected_version: number }) =>
    api.post<ReferralDetail>(`/api/v1/referrals/${id}/assign`, body),
  );

export const useBookAppointment = (id: string) =>
  useReferralMutation((body: BookingInput) =>
    api.post<ReferralDetail>(`/api/v1/referrals/${id}/appointments`, body),
  );

function useInvalidateReferral(id: string) {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: keys.referral(id) });
    void qc.invalidateQueries({ queryKey: ["referrals"] });
    void qc.invalidateQueries({ queryKey: ["tasks"] });
    void qc.invalidateQueries({ queryKey: keys.dashboard });
  };
}

export const useAppointmentOutcome = (referralId: string) => {
  const invalidate = useInvalidateReferral(referralId);
  return useMutation({
    mutationFn: (v: { id: string; outcome: "attended" | "no_show"; note?: string }) =>
      api.post(`/api/v1/appointments/${v.id}/outcome`, { outcome: v.outcome, note: v.note || null }),
    onSuccess: invalidate,
  });
};

export const useCancelAppointment = (referralId: string) => {
  const invalidate = useInvalidateReferral(referralId);
  return useMutation({
    mutationFn: (v: { id: string; reason: string }) =>
      api.post(`/api/v1/appointments/${v.id}/cancel`, { reason: v.reason }),
    onSuccess: invalidate,
  });
};

export const useAddNote = (referralId: string) => {
  const invalidate = useInvalidateReferral(referralId);
  return useMutation({
    mutationFn: (note: string) => api.post<ReferralEvent>(`/api/v1/referrals/${referralId}/notes`, { note }),
    onSuccess: invalidate,
  });
};

export const useCreateTask = (referralId: string) => {
  const invalidate = useInvalidateReferral(referralId);
  return useMutation({
    mutationFn: (body: { title: string; assignee_id?: string | null; due_at?: string | null }) =>
      api.post<Task>(`/api/v1/referrals/${referralId}/tasks`, body),
    onSuccess: invalidate,
  });
};

export const useUpdateTask = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; status: TaskStatus }) => api.patch<Task>(`/api/v1/tasks/${v.id}`, { status: v.status }),
    onSuccess: (task) => {
      void qc.invalidateQueries({ queryKey: keys.referral(task.referral_id) });
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      void qc.invalidateQueries({ queryKey: keys.dashboard });
    },
  });
};

export const useCreatePatient = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PatientInput) => api.post<Patient>("/api/v1/patients", body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["patients"] }),
  });
};

export const useUpdatePatient = (id: string) => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<PatientInput>) => api.patch<Patient>(`/api/v1/patients/${id}`, body),
    onSuccess: (p) => {
      qc.setQueryData(keys.patient(id), p);
      void qc.invalidateQueries({ queryKey: ["patients"] });
    },
  });
};

export const useRetryNotification = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.post<Notification>(`/api/v1/notifications/${id}/retry`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
};

// ---- Admin: users -----------------------------------------------------------

export interface UserInput {
  email: string;
  full_name: string;
  role: Role;
  specialty?: string | null;
  password: string;
}

export const useUsers = () =>
  useQuery({ queryKey: ["users"], queryFn: ({ signal }) => api.get<User[]>("/api/v1/users", undefined, signal) });

export const useCreateUser = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: UserInput) => api.post<User>("/api/v1/users", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["directory"] });
    },
  });
};

export const useUpdateUser = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { id: string; is_active: boolean }) => api.patch<User>(`/api/v1/users/${v.id}`, { is_active: v.is_active }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["directory"] });
    },
  });
};
