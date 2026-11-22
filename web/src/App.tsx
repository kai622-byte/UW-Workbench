import type { ReactNode } from "react";
import { Link, Navigate, Route, Routes } from "react-router";

import { AppShell } from "@/components/AppShell";
import { ClearancePage } from "@/pages/Clearance";
import { Notice } from "@/components/ui/marks";
import { useAuth } from "@/lib/auth";
import { ApprovalsPage } from "@/pages/Approvals";
import { BriefPage } from "@/pages/Brief";
import { CuoPage } from "@/pages/cuo";
import { EmailPage } from "@/pages/Email";
import { FactorsPage } from "@/pages/Factors";
import { FeedbackPage } from "@/pages/Feedback";
import { IngestionPage } from "@/pages/Ingestion";
import { IntakePage } from "@/pages/Intake";
import { OperationsPage } from "@/pages/Operations";
import { OutcomeImportsPage } from "@/pages/OutcomeImports";
import { PortfolioPage } from "@/pages/portfolio";
import { ReviewPage } from "@/pages/Review";
import { SignInPage } from "@/pages/SignIn";
import { SubmissionPage } from "@/pages/submission";
import { SuggestionsPage } from "@/pages/Suggestions";
import { WorkQueuePage } from "@/pages/WorkQueue";

export function App() {
  const { user, loading } = useAuth();
  if (loading) {
    return <p className="p-8 text-muted-foreground">Loading…</p>;
  }
  if (!user) {
    return <SignInPage />;
  }
  // A role that reads no submissions (the technical lead's) starts on its brief.
  const home = user.permissions.includes("submission:read") ? "/queue" : "/brief";
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to={home} replace />} />
        <Route path="/queue" element={<Gate permission="submission:read"><WorkQueuePage /></Gate>} />
        <Route path="/brief" element={<BriefPage />} />
        <Route path="/intake" element={<Gate permission="submission:read"><IntakePage /></Gate>} />
        <Route path="/clearance" element={<Gate permission="submission:read"><ClearancePage /></Gate>} />
        <Route path="/intake/emails/:id" element={<Gate permission="submission:read"><EmailPage /></Gate>} />
        <Route path="/submissions/:id" element={<Gate permission="submission:read"><SubmissionPage /></Gate>} />
        <Route path="/submissions/:id/review" element={<Gate permission="submission:read"><ReviewPage /></Gate>} />
        <Route path="/feedback" element={<Gate permission={["feedback:read", "config:read"]}><FeedbackPage /></Gate>} />
        <Route path="/suggestions" element={<Gate permission="suggestion:read"><SuggestionsPage /></Gate>} />
        <Route path="/cuo/:panel?" element={<Gate permission="config:read"><CuoPage /></Gate>} />
        <Route path="/approvals" element={<Gate permission="config:approve"><ApprovalsPage /></Gate>} />
        <Route path="/portfolio/:view?" element={<Gate permission="portfolio:read"><PortfolioPage /></Gate>} />
        <Route path="/operations" element={<Gate permission="operations:read"><OperationsPage /></Gate>} />
        <Route path="/ingestion" element={<Gate permission="ingestion:manage"><IngestionPage /></Gate>} />
        <Route path="/factors" element={<Gate permission="submission:read"><FactorsPage /></Gate>} />
        <Route path="/outcome-imports" element={<Gate permission="outcome:import"><OutcomeImportsPage /></Gate>} />
        <Route path="*" element={<Navigate to={home} replace />} />
      </Route>
    </Routes>
  );
}

/**
 * A page opened by its address by someone whose roles do not open it: say so, rather
 * than wait on requests the API refuses. The API still enforces every permission. With
 * several permissions, any one of them opens the page.
 */
function Gate({ permission, children }: { permission: string | string[]; children: ReactNode }) {
  const { user } = useAuth();
  const any = typeof permission === "string" ? [permission] : permission;
  if (any.some((p) => user?.permissions.includes(p))) return children;
  const readsSubmissions = user?.permissions.includes("submission:read");
  return (
    <div className="max-w-xl space-y-3">
      <Notice kind="held" role="alert">
        Your role does not open this page. Ask whoever manages access if you need it.
      </Notice>
      <Link to={readsSubmissions ? "/queue" : "/brief"} className="link">
        {readsSubmissions ? "Back to the work queue" : "Back to your brief"}
      </Link>
    </div>
  );
}
