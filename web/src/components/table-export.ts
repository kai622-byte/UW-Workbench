/**
 * What a table's export writes: every row that matches the screen's filters, not only the
 * page in view. The API gives a list a page at a time and caps the page's size, so the
 * rows are read page by page until the count the API reports is reached.
 *
 * A screen gives its own filtered request, the page size its endpoint allows, the count
 * of matches and its CSV columns; the result is what `ExportButton` (`DataTable.tsx`)
 * takes as `load`. Encoding the cells and the download stay in that button.
 */

/** One page of a screen's list, as its export reads it. */
export interface ExportPage<Row> {
  rows: Row[];
  /** How many rows match the filters in all, as the API reports it with this page. */
  matching: number;
}

export interface ExportSpec<Row> {
  /** Rows to ask for at a time: at most what the screen's endpoint allows. */
  pageSize: number;
  /** The screen's request with its filters and order as they stand, for one page. */
  page: (page: number, pageSize: number) => Promise<ExportPage<Row>>;
  /** The column names, written once. */
  header: string[];
  /** One row's cells, in the header's order. */
  cells: (row: Row) => string[];
}

/** The header row, then a row of cells for every match, in the API's order. */
export async function matchingRows<Row>(spec: ExportSpec<Row>): Promise<string[][]> {
  const rows: Row[] = [];
  for (let next = 1; ; next++) {
    const got = await spec.page(next, spec.pageSize);
    rows.push(...got.rows);
    // The count is reached, or the list shrank under the export and has no more to give.
    if (rows.length >= got.matching || got.rows.length === 0) break;
  }
  return [spec.header, ...rows.map(spec.cells)];
}
