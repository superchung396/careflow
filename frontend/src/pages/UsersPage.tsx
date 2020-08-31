import { useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { useCreateUser, useSpecialties, useUpdateUser, useUsers, type UserInput } from "../api/hooks";
import type { Role } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert, Field, Spinner } from "../components/ui";
import { formatDateTime, titleCase } from "../lib/format";

const EMPTY: UserInput = { email: "", full_name: "", role: "coordinator", specialty: null, password: "" };

export function UsersPage() {
  const { user: me } = useAuth();
  const users = useUsers();
  const specialties = useSpecialties();
  const create = useCreateUser();
  const update = useUpdateUser();
  const [form, setForm] = useState<UserInput>(EMPTY);
  const errors = create.error instanceof ApiError ? create.error.fieldErrors() : {};

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate(
      { ...form, specialty: form.role === "clinician" ? form.specialty || specialties.data?.[0] || null : null },
      { onSuccess: () => setForm(EMPTY) },
    );
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Users</h1>
          <p>Staff accounts and roles. Deactivated users can no longer sign in.</p>
        </div>
      </div>
      <div className="stack">
        <form className="card stack" onSubmit={submit} aria-label="Create user">
          <h2>Add user</h2>
          <ErrorAlert error={create.error} />
          <div className="form-grid">
            <Field label="Full name" error={errors["full_name"]}>
              <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
            </Field>
            <Field label="Email" error={errors["email"]}>
              <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
            </Field>
            <Field label="Role" error={errors["role"]}>
              <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
                <option value="coordinator">Coordinator</option>
                <option value="clinician">Clinician</option>
                <option value="admin">Admin</option>
              </select>
            </Field>
            {form.role === "clinician" && (
              <Field label="Specialty">
                <select
                  value={form.specialty ?? specialties.data?.[0] ?? ""}
                  onChange={(e) => setForm({ ...form, specialty: e.target.value })}
                >
                  {specialties.data?.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            <Field label="Initial password" error={errors["password"]}>
              <input
                type="password"
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                minLength={12}
                required
              />
            </Field>
          </div>
          <p className="muted small" style={{ margin: 0 }}>
            At least 12 characters including three of: lowercase, uppercase, digit, symbol.
          </p>
          <div>
            <button type="submit" className="primary" disabled={create.isPending}>
              Create user
            </button>
          </div>
        </form>

        <section className="card">
          <ErrorAlert error={users.error ?? update.error} />
          {users.isLoading && <Spinner />}
          {users.data && (
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Specialty</th>
                  <th>Created</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {users.data.map((u) => (
                  <tr key={u.id}>
                    <td>{u.full_name}</td>
                    <td>{u.email}</td>
                    <td>{titleCase(u.role)}</td>
                    <td>{u.specialty ?? "—"}</td>
                    <td className="nowrap">{formatDateTime(u.created_at)}</td>
                    <td>
                      <span className={`badge ${u.is_active ? "ok" : ""}`}>{u.is_active ? "Active" : "Inactive"}</span>{" "}
                      {u.id !== me?.id && (
                        <button
                          type="button"
                          className={u.is_active ? "danger" : ""}
                          disabled={update.isPending}
                          onClick={() => update.mutate({ id: u.id, is_active: !u.is_active })}
                        >
                          {u.is_active ? "Deactivate" : "Reactivate"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </>
  );
}
