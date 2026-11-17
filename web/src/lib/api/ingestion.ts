/**
 * Ingestion (`m2f-ingestion`): senders and their keys, and the deliveries outside
 * products have made. The delivery route itself is called by those products with a
 * sender's key, never by the web app.
 */

import { post, queryString, request } from "./client";
import type { Delivery, Sender } from "./contract";

/** A finding on a delivery: a check that failed, or what waits for a person. */
export interface DeliveryFinding {
  code: string;
  severity: "error" | "warning" | "info";
  message: string;
  fields: string[];
  /** The delivered document the values came from; null for values sent without one. */
  document?: string | null;
}

export interface DeliveryRow extends Omit<Delivery, "findings"> {
  findings: DeliveryFinding[];
  sender_id: string;
  sender_name: string;
  submission_reference: string | null;
  insured_name: string | null;
  /** Waits for a person: the broker contact it names is not known. */
  waiting: boolean;
}

export interface DeliveryPage {
  items: DeliveryRow[];
  total: number;
  page: number;
  page_size: number;
  waiting: number;
}

export interface DeliveryQuery {
  status?: string;
  sender_id?: string;
  q?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface BrokerChoice {
  id: string;
  name: string;
  email_domain: string | null;
}

export const ingestionApi = {
  senders: () => request<Sender[]>("/ingestion/senders"),
  createSender: (body: { name: string; product: string }) =>
    post<Sender>("/ingestion/senders", body),
  issueSenderKey: (id: string) => post<Sender>(`/ingestion/senders/${id}/key`),
  revokeSenderKey: (id: string) => post<Sender>(`/ingestion/senders/${id}/revoke`),
  deliveries: (query: DeliveryQuery) =>
    request<DeliveryPage>(`/ingestion/deliveries${queryString(query)}`),
  takeDeliveryInAgain: (id: string, brokerId?: string) =>
    post<DeliveryRow>(`/ingestion/deliveries/${id}/retry`, { broker_id: brokerId ?? null }),
  ingestionBrokers: () => request<BrokerChoice[]>("/ingestion/brokers"),
};
