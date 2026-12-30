import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api, clearToken, getToken } from "./api/client";
import { Layout } from "./components/Layout";
import { SubmitJobModal } from "./components/SubmitJobModal";
import { AuthPage } from "./pages/AuthPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DlqPage } from "./pages/DlqPage";
import { JobsPage } from "./pages/JobsPage";
import type { Tenant } from "./types";

export default function App() {
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [checking, setChecking] = useState(Boolean(getToken()));
  const [submitOpen, setSubmitOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (!getToken()) {
      setChecking(false);
      return;
    }
    api
      .me()
      .then(setTenant)
      .catch(() => {
        clearToken();
        setTenant(null);
      })
      .finally(() => setChecking(false));
  }, []);

  if (checking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-400">
        Loading QueueForge...
      </div>
    );
  }

  if (!tenant) {
    return <AuthPage onAuthenticated={setTenant} />;
  }

  const handleLogout = () => {
    clearToken();
    setTenant(null);
  };

  return (
    <BrowserRouter>
      <Layout
        email={tenant.email}
        onLogout={handleLogout}
        onOpenSubmit={() => setSubmitOpen(true)}
      >
        <Routes>
          <Route path="/" element={<DashboardPage refreshKey={refreshKey} />} />
          <Route path="/jobs" element={<JobsPage refreshKey={refreshKey} />} />
          <Route path="/dlq" element={<DlqPage refreshKey={refreshKey} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>

      <SubmitJobModal
        open={submitOpen}
        onClose={() => setSubmitOpen(false)}
        onCreated={() => setRefreshKey((k) => k + 1)}
      />
    </BrowserRouter>
  );
}
