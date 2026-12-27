"use client";
import useChunks from "../hooks/useChunks";
import AddChunkForm from "./AddChunkForm";
import ChunkTable from "./ChunkTable";
import FileUpload from "./FileUpload";

/** The vector panel: add, upload, search, edit, and delete chunks. */
export default function ItemsPanel() {
  const { chunks, reload, addChunk, editChunk, removeChunk } = useChunks();

  return (
    <div className="max-w-4xl mx-auto p-6 bg-white rounded-lg shadow-md">
      <h1 className="text-2xl font-bold mb-4 text-gray-800">Vector Chunks</h1>

      <AddChunkForm onAdd={addChunk} />
      <FileUpload onUploaded={reload} />
      <ChunkTable chunks={chunks} onEdit={editChunk} onDelete={removeChunk} />

      {chunks.length === 0 && (
        <div className="text-center py-6 text-gray-500">
          No chunks yet. Add your first chunk above or upload a document!
        </div>
      )}
    </div>
  );
}
