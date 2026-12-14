import { ArrowLeft } from "lucide-react";
import { Link, useSearchParams } from "react-router";

import { useAuth } from "@/lib/auth";

export function PortfolioReturn() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const target = params.get("returnTo");
  if (!target || !user) return null;
  const path = target.split("?", 1)[0]!;
  const operations = path === "/operations";
  if (!operations && !/^\/portfolio(\/[a-z-]+)?$/.test(path)) return null;
  if (!user.permissions.includes(operations ? "operations:read" : "portfolio:read")) return null;
  return (
    <Link to={target} className="link inline-flex items-center gap-1">
      <ArrowLeft className="size-4" aria-hidden />
      {operations ? "Back to Operations" : "Back to Portfolio"}
    </Link>
  );
}
