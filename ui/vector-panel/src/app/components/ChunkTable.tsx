import { useState } from "react";
import {
  Cell,
  Column,
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { Chunk } from "../lib/api";
import EditCell from "./EditCell";
import Pagination from "./Pagination";
import RowActions from "./RowActions";
import TableToolbar from "./TableToolbar";

const columnHelper = createColumnHelper<Chunk>();

const columns = [
  columnHelper.accessor("chunk_id", {
    header: "ID",
    meta: { className: "w-16 text-center" },
  }),
  columnHelper.accessor("text", { header: "Text" }),
  columnHelper.accessor("embedded", {
    header: "Embedded",
    cell: (info) => (info.getValue() ? "✅" : "⏳"),
    meta: { className: "w-24 text-center" },
  }),
  columnHelper.display({
    id: "actions",
    header: "Actions",
    meta: { className: "w-24 text-center" },
  }),
];

/** Helper: the CSS classes set for a column. */
const columnClass = (column: Column<Chunk>) =>
  (column.columnDef.meta as { className?: string } | undefined)?.className ?? "";

type Props = {
  chunks: Chunk[];
  onEdit: (id: string, text: string) => void;
  onDelete: (id: string) => void;
};

/**
 * Table of all chunks, with search, sorting, pages, and editing in place.
 * @param props.onEdit - Saves a new text for the chunk with this ID.
 * @param props.onDelete - Deletes the chunk with this ID.
 */
export default function ChunkTable({ chunks, onEdit, onDelete }: Props) {
  const [selected, setSelected] = useState<Chunk | null>(null);
  // Editing ends when the chunk is saved, or changed or deleted elsewhere.
  const editing = chunks.find(
    (c) => c.chunk_id === selected?.chunk_id && c.text === selected.text
  );

  const table = useReactTable({
    data: chunks,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { globalFilter: "", pagination: { pageSize: 10 } },
  });

  /** Helper: a cell's content, which is an input while its text is edited. */
  const renderCell = (cell: Cell<Chunk, unknown>) => {
    const chunk = cell.row.original;
    if (cell.column.id === "text" && chunk === editing) {
      return (
        <EditCell
          initialText={chunk.text}
          onSave={(text) => onEdit(chunk.chunk_id, text)}
          onCancel={() => setSelected(null)}
        />
      );
    }
    if (cell.column.id === "actions") {
      return editing ? null : (
        <RowActions onEdit={() => setSelected(chunk)} onDelete={() => onDelete(chunk.chunk_id)} />
      );
    }
    return flexRender(cell.column.columnDef.cell, cell.getContext());
  };

  return (
    <>
      <TableToolbar table={table} />

      <div className="overflow-hidden rounded-lg border border-gray-300 mb-4">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-100 sticky top-0">
              {table.getHeaderGroups().map(headerGroup => (
                <tr key={headerGroup.id}>
                  {headerGroup.headers.map(header => (
                    <th
                      key={header.id}
                      className={`p-3 border-b text-left font-semibold text-gray-700 ${
                        header.column.getCanSort() ? 'cursor-pointer select-none' : ''
                      } ${columnClass(header.column)}`}
                      onClick={header.column.getToggleSortingHandler()}
                    >
                      <div className="flex items-center justify-between">
                        {flexRender(
                          header.column.columnDef.header,
                          header.getContext()
                        )}
                        {{
                          asc: ' 🔼',
                          desc: ' 🔽',
                        }[header.column.getIsSorted() as string] || ''}
                      </div>
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody>
              {table.getRowModel().rows.map(row => (
                <tr key={row.id} className="border-b hover:bg-gray-50">
                  {row.getVisibleCells().map(cell => (
                    <td
                      key={cell.id}
                      className={`p-3 ${columnClass(cell.column)}`}
                    >
                      {renderCell(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <Pagination table={table} />
    </>
  );
}
