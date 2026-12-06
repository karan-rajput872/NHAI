import { Navigate, Route, Routes } from 'react-router-dom';
import { DEMO_GUEST_MODE } from './config/demoMode';
import { DprSessionProvider } from './context/DprSessionContext';
import { AppLayout } from './layouts/AppLayout';
import { AccountSettingsPage } from './pages/AccountSettingsPage';
import { AdminDiagnosticsPage } from './pages/AdminDiagnosticsPage';
import { CrossDocumentComparisonPage } from './pages/CrossDocumentComparisonPage';
import { DocumentUploadPage } from './pages/DocumentUploadPage';
import { EvidenceInspectorPage } from './pages/EvidenceInspectorPage';
import { ExtractionExplorerPage } from './pages/ExtractionExplorerPage';
import { ForgotPasswordPage } from './pages/ForgotPasswordPage';
import { LoginPage } from './pages/LoginPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { OverviewPage } from './pages/OverviewPage';
import { ProjectDetailsPage } from './pages/ProjectDetailsPage';
import { ProjectNewPage } from './pages/ProjectNewPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { RegisterPage } from './pages/RegisterPage';
import { ReportsExportsPage } from './pages/ReportsExportsPage';
import { ResetPasswordPage } from './pages/ResetPasswordPage';
import { ReviewApprovalPage } from './pages/ReviewApprovalPage';
import { RiskIntelligencePage } from './pages/RiskIntelligencePage';
import { ValidationFindingsPage } from './pages/ValidationFindingsPage';
import { VerifyEmailPage } from './pages/VerifyEmailPage';

export function App() {
  return (
    <DprSessionProvider>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route element={<AppLayout />}>
          <Route
            path="/login"
            element={
              DEMO_GUEST_MODE ? (
                <Navigate to="/dashboard" replace />
              ) : (
                <LoginPage />
              )
            }
          />
          <Route
            path="/register"
            element={
              DEMO_GUEST_MODE ? (
                <Navigate to="/dashboard" replace />
              ) : (
                <RegisterPage />
              )
            }
          />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/account" element={<AccountSettingsPage />} />
          <Route path="/dashboard" element={<OverviewPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/new" element={<ProjectNewPage />} />
          <Route path="/projects/:id" element={<ProjectDetailsPage />} />
          <Route
            path="/projects/:id/documents"
            element={<DocumentUploadPage />}
          />
          <Route
            path="/projects/:id/extraction"
            element={<ExtractionExplorerPage />}
          />
          <Route
            path="/projects/:id/findings"
            element={<ValidationFindingsPage />}
          />
          <Route
            path="/projects/:id/evidence"
            element={<EvidenceInspectorPage />}
          />
          <Route
            path="/projects/:id/evidence/:findingId"
            element={<EvidenceInspectorPage />}
          />
          <Route
            path="/projects/:id/comparison"
            element={<CrossDocumentComparisonPage />}
          />
          <Route
            path="/projects/:id/review"
            element={<ReviewApprovalPage />}
          />
          <Route
            path="/projects/:id/reports"
            element={<ReportsExportsPage />}
          />
          <Route
            path="/projects/:id/risks"
            element={<RiskIntelligencePage />}
          />
          <Route
            path="/admin/diagnostics"
            element={<AdminDiagnosticsPage />}
          />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </DprSessionProvider>
  );
}

export default App;
