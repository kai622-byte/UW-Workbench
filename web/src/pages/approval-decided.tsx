import { useRef, useState } from "react";

import { Notice } from "@/components/ui/marks";
import type { VersionDetail } from "@/lib/api";
import { versionName } from "@/pages/cuo/rules";

/** What a page says once a decision is recorded; focus goes to the page's own heading. */
export function useDecided() {
  const [said, setSaid] = useState<{ key: string; words: string } | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  return {
    heading,
    clear: () => setSaid(null),
    done: (version: VersionDetail, focus: boolean) => {
      const latest = version.approvals.at(-1);
      setSaid({ key: `${version.id}:${latest?.round}`, words: `${versionName(version)} ${latest?.decision}.` });
      if (focus) heading.current?.focus();
    },
    // The region stands before there is anything in it, so that what arrives is announced.
    notice: (
      <div role="status">
        {said && <Notice key={said.key} kind="done" className="mt-3">{said.words}</Notice>}
      </div>
    ),
  };
}
