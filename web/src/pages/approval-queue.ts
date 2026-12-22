import { useQuery, type QueryClient } from "@tanstack/react-query";

import { api, type VersionDetail } from "@/lib/api";

const key = ["config", "approvals"];

export function useWaiting() {
  return useQuery({ queryKey: key, queryFn: api.waitingForApproval, refetchInterval: 60_000 });
}

// The page count and navigation badge share this list. A poll that began
// before the direct read must not put the old count back.
export function reconcileWaiting(client: QueryClient, version: VersionDetail) {
  const list = client.getQueryData<VersionDetail[]>(key);
  if (!list || list.includes(version)) return;
  void client.cancelQueries({ queryKey: key, exact: true });
  if (version.status !== "submitted") {
    client.setQueryData(key, list.filter(item => item.id !== version.id));
    return;
  }
  const index = list.findIndex(item => item.id === version.id);
  client.setQueryData(key, index < 0 ? [...list, version] : list.with(index, version));
}
