/**
 * The appetite rules panel (docs/screens.md, section 8): versions of the
 * appetite rules, loading a rules file, the rules table, a rule by hand in a draft,
 * deciding rules and notes, and submitting a draft for approval.
 *
 * Every rule is worded by the API from the rule itself; which fields a rule may test,
 * and how, comes from the API's catalogue. The screen only lays them out.
 */

import { useQuery } from "@tanstack/react-query";

import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { VERSION_STATUS_WORDS } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { RulesTable } from "./table";
import { LoadRulesFile, Notes, VersionSummary } from "./version";
import { chosenVersion, VERSIONS_KEY, versionName } from "./words";

export { RuleForm } from "./form";
export { DecisionButtons, DecisionTag } from "./version";
export { versionName } from "./words";

export function RulesPanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const versions = useQuery({
    queryKey: VERSIONS_KEY,
    queryFn: () => api.versions("appetite_rules"),
  });
  const version = chosenVersion(versions.data ?? [], url.get("version"));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="type-section-header">Appetite rules</h2>
        {versions.data && versions.data.length > 1 && (
          <NativeSelect
            aria-label="Version"
            value={version?.id ?? ""}
            onChange={(event) =>
              url.update({ version: event.target.value, page: "", q: "", rule_set: "" })
            }
          >
            {versions.data.map((v) => (
              <option key={v.id} value={v.id}>
                {versionName(v)}: {VERSION_STATUS_WORDS[v.status].toLowerCase()}
              </option>
            ))}
          </NativeSelect>
        )}
        {canEdit && <LoadRulesFile onLoaded={(id) => url.update({ version: id, page: "" })} />}
      </div>
      {versions.isError && (
        <Notice kind="failed" role="alert">
          Could not load the versions: {versions.error.message}
        </Notice>
      )}
      {versions.data && !version && (
        <p className="text-muted-foreground">No appetite rules yet. Load a rules file to start.</p>
      )}
      {version && (
        <>
          <VersionSummary
            version={version}
            canEdit={canEdit}
            based={versions.data?.find((v) => v.id === version.based_on_version_id)}
          />
          {version.note_count > 0 && <Notes version={version} canEdit={canEdit} />}
          <RulesTable version={version} canEdit={canEdit && version.status === "draft"} />
        </>
      )}
    </div>
  );
}
