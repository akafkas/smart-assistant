import { Table } from "@tanstack/react-table";
import { Chunk } from "../lib/api";

/** Search box, page size, and number of chunks above the table. */
export default function TableToolbar({ table }: { table: Table<Chunk> }) {
  const { globalFilter, pagination } = table.getState();

  return (
    <div className="flex flex-wrap items-center justify-between mb-4 gap-4">
      <div className="flex items-center gap-2">
        <input
          value={globalFilter}
          onChange={e => table.setGlobalFilter(e.target.value)}
          className="border border-gray-300 px-3 py-1 rounded focus:outline-none focus:ring-2 focus:ring-blue-500"
          placeholder="Search all columns..."
        />
        {globalFilter && (
          <button
            onClick={() => table.setGlobalFilter('')}
            className="text-gray-500 hover:text-gray-700"
            title="Clear search"
          >
            ✕
          </button>
        )}
      </div>

      <div className="flex items-center gap-4">
        <select
          className="border border-gray-300 px-2 py-1 rounded focus:outline-none focus:ring-2 focus:ring-blue-500"
          value={pagination.pageSize}
          onChange={e => table.setPageSize(Number(e.target.value))}
        >
          {[5, 10, 20, 50].map(size => (
            <option key={size} value={size}>
              Show {size}
            </option>
          ))}
        </select>

        <div className="text-sm text-gray-600">
          {table.getFilteredRowModel().rows.length} chunks
        </div>
      </div>
    </div>
  );
}
