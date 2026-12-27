import { Table } from "@tanstack/react-table";
import { Chunk } from "../lib/api";

/** Page buttons of the table. Renders nothing if there is only one page. */
export default function Pagination({ table }: { table: Table<Chunk> }) {
  if (table.getPageCount() <= 1) return null;

  return (
    <div className="flex items-center justify-between mt-4">
      <div className="flex items-center gap-2">
        <button
          onClick={() => table.setPageIndex(0)}
          disabled={!table.getCanPreviousPage()}
          className="px-2 py-1 border rounded bg-gray-100 disabled:opacity-50"
        >
          ⟪
        </button>
        <button
          onClick={() => table.previousPage()}
          disabled={!table.getCanPreviousPage()}
          className="px-2 py-1 border rounded bg-gray-100 disabled:opacity-50"
        >
          ◀
        </button>
        <button
          onClick={() => table.nextPage()}
          disabled={!table.getCanNextPage()}
          className="px-2 py-1 border rounded bg-gray-100 disabled:opacity-50"
        >
          ▶
        </button>
        <button
          onClick={() => table.setPageIndex(table.getPageCount() - 1)}
          disabled={!table.getCanNextPage()}
          className="px-2 py-1 border rounded bg-gray-100 disabled:opacity-50"
        >
          ⟫
        </button>
      </div>
      <span className="text-sm text-gray-600">
        Page {table.getState().pagination.pageIndex + 1} of {table.getPageCount()}
      </span>
    </div>
  );
}
