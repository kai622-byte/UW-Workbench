import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useMemo } from "react";

import { SheetViewer } from "@/components/review/SheetViewer";
import { Notice, Working } from "@/components/ui/marks";
import { api, type DocumentInfo } from "@/lib/api";
import { isImage } from "@/lib/documents";

// The PDF renderer is large; load it only when a PDF is opened.
const PdfViewer = lazy(() =>
  import("@/components/review/PdfViewer").then((module) => ({
    default: module.PdfViewer,
  })),
);

/** A stored file shown as it is: PDF pages, a workbook's sheets, or an image. */
export function AttachmentPreview({ document }: { document: DocumentInfo }) {
  const binary = document.format === "pdf" || isImage(document);
  const content = useQuery({
    queryKey: ["document-content", document.id],
    queryFn: () => api.documentContent(document.id),
    enabled: binary,
    staleTime: Infinity,
  });
  const sheets = useQuery({
    queryKey: ["document-sheets", document.id],
    queryFn: () => api.documentSheets(document.id),
    enabled: document.format === "spreadsheet",
    staleTime: Infinity,
  });
  const error = content.error ?? sheets.error;
  if (error) {
    return (
      <Notice kind="failed" role="alert" className="p-3">
        {error.message}
      </Notice>
    );
  }
  const loading = (
    <p className="p-3 text-muted-foreground">
      <Working>Loading {document.filename}…</Working>
    </p>
  );
  if (document.format === "pdf") {
    if (!content.data) return loading;
    return (
      <Suspense fallback={loading}>
        <PdfViewer data={content.data} highlight={null} />
      </Suspense>
    );
  }
  if (document.format === "spreadsheet") {
    if (!sheets.data) return loading;
    return <SheetViewer sheets={sheets.data} cell={null} />;
  }
  if (isImage(document)) {
    if (!content.data) return loading;
    return (
      <ImageView
        data={content.data}
        type={document.content_type}
        name={document.filename}
      />
    );
  }
  return (
    <p className="p-3 text-muted-foreground">
      Files of this kind can't be shown here. Download it to open it on your
      computer.
    </p>
  );
}

function ImageView({
  data,
  type,
  name,
}: {
  data: ArrayBuffer;
  type: string;
  name: string;
}) {
  const url = useMemo(
    () => URL.createObjectURL(new Blob([data], { type })),
    [data, type],
  );
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  return <img src={url} alt={name} className="mx-auto max-h-[70vh] p-3" />;
}
