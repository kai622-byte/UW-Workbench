import { useQuery } from "@tanstack/react-query";

import { api, type Me, type NeedsYou } from "@/lib/api";

export const NEEDS_YOU = ["submissions", "needs-you"] as const;

export function useNeedsYou(user: Me | null, interval = 30_000) {
  return useQuery({
    queryKey: [...NEEDS_YOU, user?.id],
    queryFn: api.needsYou,
    enabled: !!user?.permissions.includes("submission:claim"),
    staleTime: 0,
    refetchInterval: interval,
    refetchOnWindowFocus: true,
  });
}

export const needsCount = (files: NeedsYou["files"]) => files.filter(f => f.group === "needs_you").length;
