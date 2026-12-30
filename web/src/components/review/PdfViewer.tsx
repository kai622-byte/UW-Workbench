import { getDocument, GlobalWorkerOptions, Util, type PDFDocumentProxy } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useMemo, useRef, useState } from "react";

import { Marked, Notice, Working } from "@/components/ui/marks";
import { locate, type Box, type TextRun } from "@/lib/locate";

GlobalWorkerOptions.workerSrc = workerUrl;

/** What to point at in a document: a page and quote, with the record's other quotes. */
export interface PdfHighlight {
  page: number;
  quote: string;
  anchors: string[];
}

const MAX_PAGES = 40;

export function PdfViewer({ data, highlight }: { data: ArrayBuffer; highlight: PdfHighlight | null }) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    // PDF.js takes ownership of the buffer it is given, so hand it a copy.
    const task = getDocument({ data: data.slice(0) });
    task.promise.then(
      (loaded) => !cancelled && setPdf(loaded),
      (reason: unknown) => !cancelled && setError(String(reason)),
    );
    return () => {
      cancelled = true;
      void task.destroy();
    };
  }, [data]);

  if (error) {
    return (
      <Notice kind="failed" role="alert" className="p-4">
        This PDF could not be displayed: {error}
      </Notice>
    );
  }
  if (!pdf) {
    return (
      <p className="p-4 text-muted-foreground">
        <Working>Loading document…</Working>
      </p>
    );
  }
  const shown = Math.min(pdf.numPages, MAX_PAGES);
  return (
    <div className="space-y-3 p-3">
      {Array.from({ length: shown }, (_, index) => (
        <PdfPage
          key={index}
          pdf={pdf}
          number={index + 1}
          highlight={highlight?.page === index + 1 ? highlight : null}
        />
      ))}
      {pdf.numPages > shown && (
        <p className="text-xs text-muted-foreground">
          Showing the first {shown} of {pdf.numPages} pages.
        </p>
      )}
    </div>
  );
}

interface Rendered {
  width: number;
  height: number;
  runs: TextRun[];
}

function PdfPage(props: { pdf: PDFDocumentProxy; number: number; highlight: PdfHighlight | null }) {
  const { pdf, number, highlight } = props;
  const frame = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const mark = useRef<HTMLDivElement>(null);
  const [rendered, setRendered] = useState<Rendered | null>(null);

  useEffect(() => {
    let cancelled = false;
    let task: { cancel: () => void } | null = null;
    void (async () => {
      const page = await pdf.getPage(number);
      const target = canvas.current;
      if (cancelled || !target || !frame.current) return;
      // Fit the page to the width of the pane.
      const available = Math.max(320, frame.current.clientWidth);
      const scale = available / page.getViewport({ scale: 1 }).width;
      const viewport = page.getViewport({ scale });
      const density = window.devicePixelRatio || 1;
      target.width = Math.floor(viewport.width * density);
      target.height = Math.floor(viewport.height * density);
      target.style.width = `${viewport.width}px`;
      target.style.height = `${viewport.height}px`;
      const render = page.render({
        canvas: target,
        viewport,
        transform: density === 1 ? undefined : [density, 0, 0, density, 0, 0],
      });
      task = render;
      const content = await page.getTextContent();
      await render.promise;
      if (cancelled) return;
      const runs: TextRun[] = [];
      for (const item of content.items) {
        if (!("str" in item) || !item.str.trim()) continue;
        const matrix = Util.transform(viewport.transform, item.transform) as number[];
        const height = Math.hypot(matrix[2]!, matrix[3]!);
        runs.push({
          text: item.str,
          left: matrix[4]!,
          top: matrix[5]! - height,
          width: item.width * scale,
          height,
        });
      }
      setRendered({ width: viewport.width, height: viewport.height, runs });
    })().catch(() => undefined); // a cancelled render rejects; nothing to do
    return () => {
      cancelled = true;
      task?.cancel();
    };
  }, [pdf, number]);

  const boxes: Box[] = useMemo(
    () => (rendered && highlight ? locate(rendered.runs, highlight.quote, highlight.anchors) : []),
    [rendered, highlight],
  );

  useEffect(() => {
    if (!highlight) return;
    const target = boxes.length > 0 ? mark.current : frame.current;
    if (!target) return;
    // When a link opened the row, a late PDF must scroll only its own pane.
    const pane = target.closest<HTMLElement>("[data-linked-source]");
    if (pane) {
      const box = target.getBoundingClientRect();
      const view = pane.getBoundingClientRect();
      pane.scrollBy({
        top: box.top - view.top + (box.height - view.height) / 2,
        left: box.left - view.left + (box.width - view.width) / 2,
      });
    } else target.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [boxes, highlight]);

  return (
    <div ref={frame} data-page={number}>
      <div
        className="relative mx-auto bg-paper ring-1 ring-border"
        style={rendered ? { width: rendered.width, height: rendered.height } : undefined}
      >
        <canvas ref={canvas} aria-label={`Page ${number}`} />
        {boxes.map((box, index) => (
          <div
            key={index}
            ref={index === 0 ? mark : undefined}
            data-testid="source-highlight"
            className="pointer-events-none absolute rounded-sm bg-highlight/45 ring-2 ring-highlight"
            style={{
              left: box.left - 3,
              top: box.top - 2,
              width: box.width + 6,
              height: box.height + 4,
            }}
          />
        ))}
      </div>
      <p className="mt-1 text-center text-xs text-muted-foreground">
        Page {number} of {pdf.numPages}
        {highlight && rendered && boxes.length === 0 && (
          <>
            {" · "}
            <Marked kind="failed">the quoted text was not found on this page</Marked>
          </>
        )}
      </p>
    </div>
  );
}
