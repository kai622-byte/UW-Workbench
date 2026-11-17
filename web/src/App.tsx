import type { ReactNode } from "react";
import { Link, Navigate, Route, Routes } from "react-router";

import { AppShell } from "@/components/AppShell";
import { ClearancePage } from "@/pages/Clearance";
import { Notice } from "@/components/ui/marks";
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
        <Route path="/cuo/:panel?" element={<Gate permission="config:read"><CuoPage /></Gate>} />
        <Route path="/approvals" element={<Gate permission="config:approve"><ApprovalsPage /></Gate>} />
        <Route path="/portfolio/:view?" element={<Gate permission="portfolio:read"><PortfolioPage /></Gate>} />
        <Route path="/ingestion" element={<Gate permission="ingestion:manage"><IngestionPage /></Gate>} />
        <Route path="*" element={<Navigate to="/queue" replace />} />
      </Route>
    </Routes>
  );
}

/**
 * A page opened by its address by someone whose roles do not open it: say so, rather
 * than wait on requests the API refuses. The API still enforces every permission.
 */
function Gate({ permission, children }: { permission: string; children: ReactNode }) {
  const { user } = useAuth();
  if (user?.permissions.includes(permission)) return children;
  return (
    <div className="max-w-xl space-y-3">
      <Notice kind="held" role="alert">
        Your role does not open this page. An administrator can change what your role may do.
      </Notice>
      <Link to="/queue" className="link">
        Back to the work queue
      </Link>
    </div>
  );
}
