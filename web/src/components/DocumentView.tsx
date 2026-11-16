/**
 * A stored document shown as it arrived, with the place a value was read from marked:
 * a page and quote in a PDF, a cell in a workbook. Used by the review screen and by
 * any topic that shows a value beside its source (contract: the Loss runs topic).
 */

import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useMemo } from "react";

import { SheetViewer } from "@/components/review/SheetViewer";
import { Notice, Working } from "@/components/ui/marks";
import { api, type DocumentInfo } from "@/lib/api";

// The PDF renderer is large; load it only when a PDF is opened.
const PdfViewer = lazy(() =>
  import("@/components/review/PdfViewer").then((module) => ({ default: module.PdfViewer })),
);

/** Where in the document to look: a page and the quoted text, or a workbook cell. */
export interface SourcePlace {
  page: number | null;
  quote: string | null;
  cell: string | null;
}

function Loading({ what }: { what: string }) {
  return (
    <p className="p-4 text-muted-foreground">
      <Working>Loading {what}…</Working>
    </p>
  );
}

export function DocumentView(props: {
  document: DocumentInfo;
  place: SourcePlace | null;
  /** Other text on the page that helps find the quote (row and column headings). */
  anchors?: string[];
}) {
  const { document, place } = props;
  const anchors = props.anchors;
  const content = useQuery({
    queryKey: ["document-content", document.id],
    queryFn: () => api.documentContent(document.id),
    enabled: document.format === "pdf",
    staleTime: Infinity,
  });
  const sheets = useQuery({
    queryKey: ["document-sheets", document.id],
    queryFn: () => api.documentSheets(document.id),
    enabled: document.format === "spreadsheet",
    staleTime: Infinity,
  });
  const highlight = useMemo(
    () =>
      place?.page && place.quote
        ? { page: place.page, quote: place.quote, anchors: anchors ?? [] }
        : null,
    [place, anchors],
  );
  const error = content.error ?? sheets.error;
  if (error) {
    return (
      <Notice kind="failed" role="alert" className="p-4">
        {error.message}
      </Notice>
    );
  }
  if (document.format === "pdf") {
    if (!content.data) return <Loading what="document" />;
    return (
      <Suspense fallback={<Loading what="document" />}>
        <PdfViewer data={content.data} highlight={highlight} />
      </Suspense>
    );
  }
  if (document.format === "spreadsheet") {
    if (!sheets.data) return <Loading what="workbook" />;
    return <SheetViewer sheets={sheets.data} cell={place?.cell ?? null} />;
  }
  return (
    <p className="p-4 text-muted-foreground">
      {document.filename} is stored unchanged, but files of this kind cannot be shown here.
    </p>
  );
}
