import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useQueryClient } from "@tanstack/react-query";

import { api, configureClient } from "../api/client";
import type { MeResponse, TokenResponse, User } from "../api/types";

// The access token lives in sessionStorage: it survives a page reload but not
// closing the tab, and is never shared across tabs. See docs/security.md for
// the trade-off versus httpOnly cookies.
const STORAGE_KEY = "careflow.token";

interface AuthState {
  user: User | null;
  permissions: Set<string>;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  /** `explicit` marks a user-initiated sign-out (vs. an expired session). */
  logout: (explicit?: boolean) => void;
  /** True after a user-initiated sign-out; the login page then starts fresh. */
  signedOutExplicitly: boolean;
  can: (permission: string) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(STORAGE_KEY));
  const [user, setUser] = useState<User | null>(null);
  const [permissions, setPermissions] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState<boolean>(() => sessionStorage.getItem(STORAGE_KEY) !== null);

  const queryClient = useQueryClient();
  const [signedOutExplicitly, setSignedOutExplicitly] = useState(false);

  const logout = useCallback((explicit = false) => {
    setSignedOutExplicitly(explicit);
    queryClient.clear(); // never leave another user's PHI in the cache
    sessionStorage.removeItem(STORAGE_KEY);
    setToken(null);
    setUser(null);
    setPermissions(new Set());
  }, [queryClient]);

  // Configure synchronously during render so child effects issued on the same
  // commit already send the token.
  configureClient({ token: () => token, onUnauthorized: () => logout(false) });

  useEffect(() => {
    if (!token || user) return;
    let cancelled = false;
    api
      .get<MeResponse>("/api/v1/auth/me")
      .then((me) => {
        if (cancelled) return;
        setUser(me.user);
        setPermissions(new Set(me.permissions));
      })
      .catch(() => !cancelled && logout(false))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [token, user, logout]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post<TokenResponse>("/api/v1/auth/login", { email, password });
    sessionStorage.setItem(STORAGE_KEY, res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    setPermissions(new Set(res.permissions));
    setSignedOutExplicitly(false);
    setLoading(false);
  }, []);

  const value = useMemo<AuthState>(
    () => ({ user, permissions, loading, login, logout, signedOutExplicitly, can: (p) => permissions.has(p) }),
    [user, permissions, loading, login, logout, signedOutExplicitly],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
