import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../App";
import { referralFixture } from "./fixtures";
import { coordinator, coordinatorPermissions, mockApi, renderWithProviders } from "./utils";

afterEach(() => vi.unstubAllGlobals());

const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 25 });

describe("authentication flow", () => {
  it("redirects to login, signs in and lands on the requested worklist", async () => {
    const fetchMock = mockApi((url, init) => {
      if (url.pathname === "/api/v1/auth/login" && init.method === "POST") {
        return { body: { access_token: "t0k", token_type: "bearer", expires_in: 3600, user: coordinator, permissions: coordinatorPermissions } };
      }
      if (url.pathname === "/api/v1/referrals/specialties") return { body: ["Cardiology"] };
      if (url.pathname === "/api/v1/referrals") return { body: page([referralFixture()]) };
      return undefined;
    });

    renderWithProviders(<AppRoutes />, { route: "/referrals" });
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Email"), "coordinator@careflow.example");
    await user.type(screen.getByLabelText("Password"), "CareFlow-Demo-2020!");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Referrals" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "REF-1042" })).toBeInTheDocument();
    expect(screen.getByText("Due in 5h")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New referral" })).toBeInTheDocument();
    // Coordinators do not see the admin-only audit log.
    expect(screen.queryByRole("link", { name: "Audit log" })).not.toBeInTheDocument();
    expect(sessionStorage.getItem("careflow.token")).toBe("t0k");

    const loginCall = fetchMock.mock.calls.find(([u]) => String(u).includes("/auth/login"));
    expect(JSON.parse(String(loginCall?.[1]?.body))).toEqual({
      email: "coordinator@careflow.example",
      password: "CareFlow-Demo-2020!",
    });
  });

  it("shows the API error on bad credentials", async () => {
    mockApi((url) =>
      url.pathname === "/api/v1/auth/login"
        ? { status: 401, body: { error: { code: "unauthorized", message: "Invalid email or password" } } }
        : undefined,
    );
    renderWithProviders(<AppRoutes />, { route: "/login" });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Email"), "x@careflow.example");
    await user.type(screen.getByLabelText("Password"), "nope");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password");
  });
});

describe("referral detail", () => {
  function signedIn() {
    sessionStorage.setItem("careflow.token", "t0k");
  }

  it("declines a referral with a reason and the current version", async () => {
    signedIn();
    let current = referralFixture();
    const fetchMock = mockApi((url, init) => {
      if (url.pathname === "/api/v1/auth/me") return { body: { user: coordinator, permissions: coordinatorPermissions } };
      if (url.pathname === "/api/v1/referrals/r-1/transitions" && init.method === "POST") {
        current = referralFixture({
          status: "declined",
          closed_reason: "Out of network",
          available_actions: [],
          sla: { state: "not_applicable", due_at: current.sla.due_at, remaining_seconds: null },
          version: 4,
        });
        return { body: current };
      }
      if (url.pathname === "/api/v1/referrals/r-1") return { body: current };
      return undefined;
    });

    renderWithProviders(<AppRoutes />, { route: "/referrals/r-1" });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Decline" }));

    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Decline" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Reason/), "Out of network");
    await user.click(confirm);

    await waitFor(() => expect(screen.getAllByText("Declined").length).toBeGreaterThan(0));
    expect(screen.getByText("Out of network")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Triage" })).not.toBeInTheDocument();

    const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/transitions"));
    expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({
      action: "decline",
      reason: "Out of network",
      expected_version: 3,
    });
  });

  it("offers booking only once triaged", async () => {
    signedIn();
    mockApi((url) => {
      if (url.pathname === "/api/v1/auth/me") return { body: { user: coordinator, permissions: coordinatorPermissions } };
      if (url.pathname === "/api/v1/referrals/r-1") {
        return { body: referralFixture({ status: "triaged", available_actions: ["decline", "cancel"] }) };
      }
      return undefined;
    });
    renderWithProviders(<AppRoutes />, { route: "/referrals/r-1" });
    expect(await screen.findByRole("button", { name: "Book appointment" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Triage" })).not.toBeInTheDocument();
  });
});

describe("sign out", () => {
  it("does not send the next user back to the previous user's page", async () => {
    sessionStorage.setItem("careflow.token", "t0k");
    mockApi((url, init) => {
      if (url.pathname === "/api/v1/auth/me") return { body: { user: coordinator, permissions: coordinatorPermissions } };
      if (url.pathname === "/api/v1/auth/login" && init.method === "POST") {
        return { body: { access_token: "t1", token_type: "bearer", expires_in: 3600, user: coordinator, permissions: coordinatorPermissions } };
      }
      if (url.pathname === "/api/v1/tasks") return { body: page([]) };
      if (url.pathname === "/api/v1/dashboard") return { status: 503, body: { error: { code: "x", message: "dash" } } };
      return undefined;
    });
    renderWithProviders(<AppRoutes />, { route: "/tasks" });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Sign out" }));
    await user.type(await screen.findByLabelText("Email"), "coordinator@careflow.example");
    await user.type(screen.getByLabelText("Password"), "pw");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Welcome, Casey Coordinator" })).toBeInTheDocument();
  });
});

describe("reassignment", () => {
  it("reassigns the clinician with the current version", async () => {
    sessionStorage.setItem("careflow.token", "t0k");
    const doc = { id: "u-doc2", full_name: "Dr. Robin Patel", role: "clinician", specialty: "Cardiology" };
    let current = referralFixture({ status: "triaged", available_actions: ["decline", "cancel"] });
    const fetchMock = mockApi((url, init) => {
      if (url.pathname === "/api/v1/auth/me") return { body: { user: coordinator, permissions: coordinatorPermissions } };
      if (url.pathname === "/api/v1/users/directory") return { body: [doc] };
      if (url.pathname === "/api/v1/referrals/r-1/assign" && init.method === "POST") {
        current = { ...current, assigned_clinician: doc as never, version: 4 };
        return { body: current };
      }
      if (url.pathname === "/api/v1/referrals/r-1") return { body: current };
      return undefined;
    });
    renderWithProviders(<AppRoutes />, { route: "/referrals/r-1" });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Change" }));
    await user.selectOptions(await screen.findByLabelText("Assigned clinician"), await screen.findByRole("option", { name: "Dr. Robin Patel" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Dr. Robin Patel")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith("/assign"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ assigned_clinician_id: "u-doc2", expected_version: 3 });
  });
});
