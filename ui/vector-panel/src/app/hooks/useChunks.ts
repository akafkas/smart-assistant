import { useCallback, useEffect, useState } from "react";
import { Chunk, WS_BASE_URL, createChunk, deleteChunk, listChunks, updateChunk } from "../lib/api";

/** Helper: whether the list contains a chunk with this ID. */
const has = (chunks: Chunk[], id: string) => chunks.some((c) => c.chunk_id === id);

/**
 * Helper: replace the chunk with the same ID, or add it. The same change can arrive
 * twice, as the response to our request and over the WebSocket, and this keeps it
 * from appearing twice.
 */
const upsert = (chunks: Chunk[], chunk: Chunk) =>
  has(chunks, chunk.chunk_id)
    ? chunks.map((c) => (c.chunk_id === chunk.chunk_id ? chunk : c))
    : [...chunks, chunk];

/** Helper: the list without the chunk with this ID. */
const remove = (chunks: Chunk[], id: string) => chunks.filter((c) => c.chunk_id !== id);

/**
 * Loads all chunks and keeps them up to date with live updates from the backend.
 * @returns The chunks, and functions to reload, add, edit, and remove them.
 */
export default function useChunks() {
  const [chunks, setChunks] = useState<Chunk[]>([]);

  /** Load all chunks again. A failure is only logged. */
  const reload = useCallback(
    () => listChunks().then(setChunks).catch((err) => console.error("Failed to load chunks", err)),
    []
  );

  useEffect(() => {
    reload();

    // Live updates from other tabs and the embedding worker
    const socket = new WebSocket(`${WS_BASE_URL}/ws/updates`);
    socket.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      switch (msg.event) {
        case "item_created":
        case "item_updated":
          setChunks((prev) => upsert(prev, msg.item));
          break;
        case "item_deleted":
          setChunks((prev) => remove(prev, msg.chunk_id));
          break;
        case "item_embedded":
          setChunks((prev) =>
            prev.map((c) => (c.chunk_id === msg.chunk_id ? { ...c, embedded: true } : c))
          );
          break;
        default:
          console.warn("Unknown update event:", msg.event);
      }
    };
    return () => socket.close();
  }, [reload]);

  /**
   * Add a text as a new chunk.
   * @returns Whether it was saved, so the form knows when to clear.
   */
  const addChunk = async (text: string) => {
    try {
      const chunk = await createChunk(text);
      // If the WebSocket was faster, its copy may already be marked as embedded.
      setChunks((prev) => (has(prev, chunk.chunk_id) ? prev : [...prev, chunk]));
      return true;
    } catch (err) {
      console.error("Failed to add chunk", err);
      return false;
    }
  };

  /** Save a new text for a chunk. A failure is only logged. */
  const editChunk = async (id: string, text: string) => {
    try {
      const chunk = await updateChunk(id, text);
      setChunks((prev) => upsert(prev, chunk));
    } catch (err) {
      console.error("Failed to update chunk", err);
    }
  };

  /** Delete a chunk. A failure is only logged. */
  const removeChunk = async (id: string) => {
    try {
      await deleteChunk(id);
      setChunks((prev) => remove(prev, id));
    } catch (err) {
      console.error("Failed to delete chunk", err);
    }
  };

  return { chunks, reload, addChunk, editChunk, removeChunk };
}
