const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
export const WS_BASE_URL = API_BASE_URL.replace(/^http/, "ws");

export type Chunk = {
  chunk_id: string;
  text: string;
  embedded: boolean;
  doc_id?: string;
};

/**
 * Helper: send a JSON request to the backend.
 * @returns The parsed response. Rejects with the backend's message on an error status.
 */
async function request<T>(path: string, method = "GET", body?: object): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: body && { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${method} ${path} failed: ${await res.text()}`);
  return res.json();
}

/** Fetch all chunks. */
export const listChunks = () => request<Chunk[]>("/chunks");

/** Store a text as a new chunk and return it. */
export const createChunk = (text: string) => request<Chunk>("/chunks/text", "POST", { text });

/** Replace the text of a chunk and return the result. */
export const updateChunk = (id: string, text: string) =>
  request<Chunk>(`/chunks/${id}`, "PUT", { text });

/** Delete a chunk. */
export const deleteChunk = (id: string) => request<object>(`/chunks/${id}`, "DELETE");

/**
 * Upload a document. Uses XMLHttpRequest, because fetch does not report upload progress.
 * @param onProgress - Receives the progress in percent.
 * @returns Resolves when the document is stored. Rejects if the upload failed.
 */
export function uploadFile(file: File, onProgress: (percent: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append("file", file);

    const xhr = new XMLHttpRequest();
    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    });
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? resolve()
        : reject(new Error(`Upload failed with status ${xhr.status}`));
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.open("POST", `${API_BASE_URL}/upload`);
    xhr.send(formData);
  });
}
