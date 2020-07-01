import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";

import { ErrorAlert } from "../components/ui";
import { useAuth } from "../auth/AuthContext";

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from ?? "/";
  if (user) return <Navigate to={from} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <form className="card stack" onSubmit={submit} aria-labelledby="login-title">
          <div>
            <h1 id="login-title">Sign in to CareFlow</h1>
            <p className="muted">Specialist referral coordination</p>
          </div>
          <ErrorAlert error={error} />
          <label>
            Email
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button className="primary" type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
        {import.meta.env.VITE_SHOW_DEMO_ACCOUNTS !== "false" && (
        <div className="demo-accounts">
          Demo accounts (password <code>CareFlow-Demo-2020!</code>): <code>coordinator@careflow.example</code>,{" "}
          <code>clinician@careflow.example</code>, <code>admin@careflow.example</code>
        </div>
        )}
      </div>
    </div>
  );
}
