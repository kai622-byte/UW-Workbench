/**
 * The only place the web app talks to the outside world: the workbench API.
 *
 * One file per stage holds its types and calls; this index re-exports them and joins
 * the calls into `api`. A lane adds its stage's file with one line in each list.
 */

export * from "./client";
export * from "./account";
export * from "./submission";
export * from "./intake";
export * from "./views";
export * from "./contract";
export * from "./config";
export * from "./clearance";
export * from "./guide";
export * from "./triage";
export * from "./rows";
export * from "./risk";
export * from "./handoff";
export * from "./portfolio";
export * from "./operations";
export * from "./ingestion";
export * from "./property";
export * from "./unattended";
export * from "./suggestions";
export * from "./followups";
export * from "./agent";
export * from "./key-figures";
export * from "./brokers";

import { accountApi } from "./account";
import { submissionApi } from "./submission";
import { intakeApi } from "./intake";
import { viewsApi } from "./views";
import { contractApi } from "./contract";
import { configApi } from "./config";
import { clearanceApi } from "./clearance";
import { guideApi } from "./guide";
import { triageApi } from "./triage";
import { rowsApi } from "./rows";
import { riskApi } from "./risk";
import { handoffApi } from "./handoff";
import { portfolioApi } from "./portfolio";
import { operationsApi } from "./operations";
import { ingestionApi } from "./ingestion";
import { propertyApi } from "./property";
import { unattendedApi } from "./unattended";
import { suggestionsApi } from "./suggestions";
import { followupsApi } from "./followups";
import { agentApi } from "./agent";
import { keyFiguresApi } from "./key-figures";
import { brokersApi } from "./brokers";

export const api = {
  ...accountApi,
  ...submissionApi,
  ...intakeApi,
  ...viewsApi,
  ...contractApi,
  ...configApi,
  ...clearanceApi,
  ...guideApi,
  ...triageApi,
  ...rowsApi,
  ...riskApi,
  ...handoffApi,
  ...portfolioApi,
  ...operationsApi,
  ...ingestionApi,
  ...propertyApi,
  ...unattendedApi,
  ...suggestionsApi,
  ...followupsApi,
  ...agentApi,
  ...keyFiguresApi,
  ...brokersApi,
};
