import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import { makeQueryClient } from "../App";
import { AuthProvider } from "../auth/AuthContext";

type Handler = (url: URL, init: RequestInit) => { status?: number; body: unknown } | undefined;

/** Stub fetch with a tiny router: return undefined from the handler to 404. */
export function mockApi(handler: Handler) {
  const fetchMock = vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = new URL(input, "http://localhost");
    const res = handler(url, init);
    if (!res) return new Response(JSON.stringify({ error: { code: "not_found", message: "not mocked" } }), { status: 404 });
    return new Response(JSON.stringify(res.body), { status: res.status ?? 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function renderWithProviders(ui: ReactElement, { route = "/" }: { route?: string } = {}) {
  const client = makeQueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

export const coordinator = {
  id: "u-coord",
  email: "coordinator@careflow.example",
  full_name: "Casey Coordinator",
  role: "coordinator",
  specialty: null,
  is_active: true,
  created_at: "2026-11-01T00:00:00Z",
};

export const coordinatorPermissions = [
  "patient:read",
  "patient:write",
  "referral:read",
  "referral:create",
  "referral:triage",
  "referral:decline",
  "referral:cancel",
  "appointment:book",
  "appointment:cancel",
  "task:write",
  "dashboard:read",
  "user:directory",
  "notification:read",
];
