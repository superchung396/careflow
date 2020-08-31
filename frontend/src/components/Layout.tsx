import { NavLink, Outlet } from "react-router";

import { useAuth } from "../auth/AuthContext";
import { titleCase } from "../lib/format";

export function Layout() {
  const { user, can, logout } = useAuth();
  const signOut = () => logout(true);
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/favicon.svg" alt="" width={26} height={26} /> CareFlow
        </div>
        <nav aria-label="Main" className="stack" style={{ gap: ".15rem" }}>
          <NavLink to="/" end>
            Dashboard
          </NavLink>
          <NavLink to="/referrals">Referrals</NavLink>
          <NavLink to="/tasks">My tasks</NavLink>
          <NavLink to="/schedule">Schedule</NavLink>
          <NavLink to="/patients">Patients</NavLink>
          {can("notification:read") && <NavLink to="/notifications">Notifications</NavLink>}
          {can("audit:read") && <NavLink to="/audit">Audit log</NavLink>}
          {can("user:manage") && <NavLink to="/users">Users</NavLink>}
        </nav>
        <div className="spacer" />
        {user && (
          <div className="who">
            <strong>{user.full_name}</strong>
            {titleCase(user.role)}
            {user.specialty ? ` · ${user.specialty}` : ""}
            <div style={{ marginTop: ".5rem" }}>
              <button type="button" onClick={signOut}>
                Sign out
              </button>
            </div>
          </div>
        )}
      </aside>
      <div>
        <div className="demo-banner">Demo environment — all patients and staff are synthetic.</div>
        <main className="main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
