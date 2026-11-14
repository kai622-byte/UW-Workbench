import { Navigate, Route, Routes } from "react-router";

import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth";
import { SignInPage } from "@/pages/SignIn";
import { SubmissionPage } from "@/pages/Submission";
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
        <Route path="/submissions/:id" element={<SubmissionPage />} />
        <Route path="*" element={<Navigate to="/queue" replace />} />
      </Route>
    </Routes>
  );
}
