/**
 * The list of brokers the configuration owner and approver keep: every broker with its
 * offices and contacts, and removing one that nothing refers to.
 */

import { post, request } from "./client";
import type { BrokerKind } from "./intake";

export interface ListedBroker {
  id: string;
  name: string;
  kind: BrokerKind;
  appointed: boolean;
  email_domain: string | null;
  offices: { id: string; name: string; city: string | null; state: string | null }[];
  contacts: { id: string; name: string; email: string }[];
  added_at: string;
  removable: boolean;
  /** Why it cannot be removed, in the refusal's words; null when it can. */
  refusal: string | null;
}

export interface BrokerRemoved {
  id: string;
  name: string;
  offices_removed: number;
  contacts_removed: number;
}

export const brokersApi = {
  brokers: () => request<ListedBroker[]>("/brokers"),
  removeBroker: (id: string, reason: string) => post<BrokerRemoved>(`/brokers/${id}/remove`, { reason }),
};
