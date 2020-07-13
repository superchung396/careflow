import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, buildQuery, configureClient } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
  configureClient({ token: () => null, onUnauthorized: () => {} });
});

describe("buildQuery", () => {
  it("skips empty values and repeats arrays", () => {
    expect(buildQuery({ a: "1", b: undefined, c: "", d: ["x", "y"], e: false })).toBe("?a=1&d=x&d=y&e=false");
    expect(buildQuery({})).toBe("");
  });
});

describe("request", () => {
  it("sends the bearer token and parses JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    configureClient({ token: () => "tkn", onUnauthorized: () => {} });

    await expect(api.get("/api/v1/x", { page: 2 })).resolves.toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/x?page=2");
    expect((init.headers as Record<string, string>)["Authorization"]).toBe("Bearer tkn");
  });

  it("maps the API error envelope to ApiError with field errors", async () => {
    const body = {
      error: {
        code: "validation_failed",
        message: "Request validation failed",
        details: { errors: [{ loc: ["body", "phone"], msg: "Value error, phone must contain digits" }] },
      },
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 422 })));
    const err = await api.post("/api/v1/patients", {}).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(422);
    expect((err as ApiError).fieldErrors()).toEqual({ phone: "phone must contain digits" });
  });

  it("invokes onUnauthorized for 401 when a token was sent", async () => {
    const onUnauthorized = vi.fn();
    configureClient({ token: () => "expired", onUnauthorized });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "unauthorized", message: "Token expired" } }), { status: 401 })),
    );
    await expect(api.get("/api/v1/auth/me")).rejects.toMatchObject({ status: 401, message: "Token expired" });
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });

  it("reports network failures clearly", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(api.get("/api/v1/x")).rejects.toMatchObject({ code: "network_error" });
  });
});
