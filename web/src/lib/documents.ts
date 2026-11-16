import { api, type DocumentInfo } from "@/lib/api";

export const isImage = (document: DocumentInfo) =>
  document.content_type.startsWith("image/");

/** Whether the screen can show this file, rather than only offer it to download. */
export function canPreview(document: DocumentInfo): boolean {
  return document.format !== "other" || isImage(document);
}

/** Save the original file, unchanged, under its own name. */
export async function downloadDocument(document: DocumentInfo): Promise<void> {
  const data = await api.documentContent(document.id);
  const url = URL.createObjectURL(
    new Blob([data], { type: document.content_type }),
  );
  const link = window.document.createElement("a");
  link.href = url;
  link.download = document.filename;
  window.document.body.append(link);
  link.click();
  link.remove();
  // Give the browser a moment to start the download before the address is released.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
