import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { Layout } from "@/components/Layout";
import { LoginPage } from "@/routes/LoginPage";
import { DashboardPage } from "@/routes/DashboardPage";
import { UsersPage } from "@/routes/UsersPage";
import { RolesPage } from "@/routes/RolesPage";
import { AlertsPage } from "@/routes/AlertsPage";
import { IncidentsPage } from "@/routes/IncidentsPage";
import { DevicesPage } from "@/routes/DevicesPage";
import { PoliciesPage } from "@/routes/PoliciesPage";
import { AuditLogsPage } from "@/routes/AuditLogsPage";
import { ReportsPage } from "@/routes/ReportsPage";
import { ModelPerformancePage } from "@/routes/ModelPerformancePage";
import { SettingsPage } from "@/routes/SettingsPage";
import { AuthorizationsPage } from "@/routes/AuthorizationsPage";
import { AccessWindowsPage } from "@/routes/AccessWindowsPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <BrowserRouter>
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route
                element={
                  <ProtectedRoute>
                    <Layout />
                  </ProtectedRoute>
                }
              >
                <Route path="/" element={<DashboardPage />} />
                <Route path="/users" element={<UsersPage />} />
                <Route path="/roles" element={<RolesPage />} />
                <Route path="/alerts" element={<AlertsPage />} />
                <Route path="/incidents" element={<IncidentsPage />} />
                <Route path="/devices" element={<DevicesPage />} />
                <Route path="/policies" element={<PoliciesPage />} />
                <Route path="/authorizations" element={<AuthorizationsPage />} />
                <Route path="/access-windows" element={<AccessWindowsPage />} />
                <Route path="/audit" element={<AuditLogsPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/models" element={<ModelPerformancePage />} />
                <Route path="/settings" element={<SettingsPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AuthProvider>
        </BrowserRouter>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
