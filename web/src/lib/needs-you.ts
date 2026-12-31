import { useQuery } from "@tanstack/react-query";

import { api, type Me, type NeedsYou } from "@/lib/api";

export const NEEDS_YOU = ["submissions", "needs-you"] as const;

/** `false`: follows the answers the shell asks for, and asks for none itself. */
export function useNeedsYou(user: Me | null, interval: number | false = 30_000) {
  return useQuery({
    queryKey: [...NEEDS_YOU, user?.id],
    queryFn: api.needsYou,
    enabled: !!user?.permissions.includes("submission:claim"),
    staleTime: 0,
    refetchInterval: ({ state }) => interval && state.data?.files.some(f => f.running) ? 10_000 : interval,
    refetchOnMount: interval !== false,
    refetchOnWindowFocus: interval !== false,
  });
}

export const needsCount = (files: NeedsYou["files"]) => files.filter(f => f.group === "needs_you").length;
