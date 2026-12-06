# Authentication Integration Report

- **Frontend Routes Wired (`App.tsx`):** `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/account` (`AccountSettingsPage`).
- **Centralized State (`DprSessionContext.tsx` & `api.ts`):** All DPR modules (`OverviewPage`, `ProjectsPage`, `DocumentUploadPage`, `ExtractionExplorerPage`, `CrossDocumentComparisonPage`, `RiskIntelligencePage`, `ReportsExportsPage`) share `currentUser`, `authState`, `isRegisteredUser`, single-flight `tryRefreshAccessToken()`, and Remember Me storage.
- **Navigation (`Sidebar.tsx` & `Topbar.tsx`):** Registered users see their profile link (`/account`) and `Sign out`; guests/visitors see `Guest Workspace` badge + `Sign in` + `Create Account`, while retaining access to guest-enabled DPR workflows.
