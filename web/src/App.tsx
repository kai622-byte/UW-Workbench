import { Navigate, Route, Routes } from "react-router";

import { AppShell } from "@/components/AppShell";
import { ClearancePage } from "@/pages/Clearance";
import { useAuth } from "@/lib/auth";
import { ApprovalsPage } from "@/pages/Approvals";
import { CuoPage } from "@/pages/cuo";
import { EmailPage } from "@/pages/Email";
import { IngestionPage } from "@/pages/Ingestion";
import { IntakePage } from "@/pages/Intake";
import { PortfolioPage } from "@/pages/portfolio";
import { ReviewPage } from "@/pages/Review";
import { SignInPage } from "@/pages/SignIn";
import { SubmissionPage } from "@/pages/submission";
import { WorkQueuePage } from "@/pages/WorkQueue";

export function App() {
  const { user, loading } = useAuth();
  if (loading) {
    return <p className="p-8 text-muted-foreground">Loading…</p>;
  }
  if (!user) {
    return <SignInPage />;
  }
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/queue" replace />} />
        <Route path="/queue" element={<WorkQueuePage />} />
        <Route path="/intake" element={<IntakePage />} />
        <Route path="/clearance" element={<ClearancePage />} />
        <Route path="/intake/emails/:id" element={<EmailPage />} />
        <Route path="/submissions/:id" element={<SubmissionPage />} />
        <Route path="/submissions/:id/review" element={<ReviewPage />} />
        <Route path="/cuo/:panel?" element={<CuoPage />} />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/portfolio/:view?" element={<PortfolioPage />} />
        <Route path="/ingestion" element={<IngestionPage />} />
        <Route path="*" element={<Navigate to="/queue" replace />} />
      </Route>
    </Routes>
  );
}
