import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";

import { ApiError } from "./api/client";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import { AuditPage } from "./pages/AuditPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { NewReferralPage } from "./pages/NewReferralPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { PatientDetailPage } from "./pages/PatientDetailPage";
import { PatientsPage } from "./pages/PatientsPage";
import { ReferralDetailPage } from "./pages/ReferralDetailPage";
import { ReferralsPage } from "./pages/ReferralsPage";
import { SchedulePage } from "./pages/SchedulePage";
import { TasksPage } from "./pages/TasksPage";
import { UsersPage } from "./pages/UsersPage";

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: true,
        retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
      },
    },
  });
}

function RequireAuth({ children, permission }: { children: ReactNode; permission?: string }) {
  const { user, loading, can, signedOutExplicitly } = useAuth();
  const location = useLocation();
  if (loading) return <div className="main"><Spinner /></div>;
  if (!user) {
    // After an explicit sign-out the next person starts at the dashboard; after
    // session expiry we return the same user to where they were.
    const state = signedOutExplicitly ? undefined : { from: location.pathname + location.search };
    return <Navigate to="/login" replace state={state} />;
  }
  if (permission && !can(permission)) {
    return (
      <div role="alert" className="alert error">
        You do not have permission to view this page.
      </div>
    );
  }
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="referrals" element={<ReferralsPage />} />
        <Route
          path="referrals/new"
          element={
            <RequireAuth permission="referral:create">
              <NewReferralPage />
            </RequireAuth>
          }
        />
        <Route path="referrals/:id" element={<ReferralDetailPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="schedule" element={<SchedulePage />} />
        <Route path="patients" element={<PatientsPage />} />
        <Route path="patients/:id" element={<PatientDetailPage />} />
        <Route
          path="notifications"
          element={
            <RequireAuth permission="notification:read">
              <NotificationsPage />
            </RequireAuth>
          }
        />
        <Route
          path="audit"
          element={
            <RequireAuth permission="audit:read">
              <AuditPage />
            </RequireAuth>
          }
        />
        <Route
          path="users"
          element={
            <RequireAuth permission="user:manage">
              <UsersPage />
            </RequireAuth>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  const [client] = useState(makeQueryClient);
  return (
    <QueryClientProvider client={client}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
