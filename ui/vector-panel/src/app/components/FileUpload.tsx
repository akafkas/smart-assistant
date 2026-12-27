import { useRef, useState } from "react";
import { uploadFile } from "../lib/api";

const ALLOWED_EXTENSIONS = [".pdf", ".md", ".json"];

/**
 * Area for dropping or choosing a document, with the upload progress.
 * @param props.onUploaded - Called after a successful upload.
 */
export default function FileUpload({ onUploaded }: { onUploaded: () => void }) {
  const [isDragging, setIsDragging] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  /** Upload a file. An unsupported type or a failure is reported in an alert. */
  const upload = async (file?: File) => {
    if (!file) return;
    if (!ALLOWED_EXTENSIONS.some((extension) => file.name.toLowerCase().endsWith(extension))) {
      alert("Invalid file type. Please upload a PDF, Markdown, or JSON file.");
      return;
    }

    setProgress(0);
    try {
      await uploadFile(file, setProgress);
      onUploaded();
    } catch (err) {
      console.error("Upload error:", err);
      alert(`Upload failed: ${err instanceof Error ? err.message : "Unknown error"}`);
    } finally {
      setProgress(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  /** Allow dropping here, and highlight the area. */
  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  /** Upload the first dropped file. */
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    upload(e.dataTransfer.files[0]);
  };

  return (
    <div className="mb-6">
      <div
        className={`border-2 border-dashed rounded-lg p-6 text-center ${
          isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300'
        }`}
        onDragOver={handleDragOver}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
      >
        <div className="mb-3">
          <svg className="mx-auto h-12 w-12 text-gray-400" stroke="currentColor" fill="none" viewBox="0 0 48 48" aria-hidden="true">
            <path
              d="M24 8l-8 8h6v14h4V16h6l-8-8z"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <path
              d="M10 38v-8H6v12h36V30h-4v8H10z"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </div>
        <p className="text-sm text-gray-600 mb-1">
          Drag and drop your file here, or
        </p>
        <input
          ref={fileInputRef}
          type="file"
          accept={ALLOWED_EXTENSIONS.join(",")}
          onChange={(e) => upload(e.target.files?.[0])}
          className="hidden"
          id="file-upload"
        />
        <label
          htmlFor="file-upload"
          className="inline-block bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 transition-colors cursor-pointer"
        >
          Browse Files
        </label>
        <p className="mt-2 text-xs text-gray-500">
          Supported formats: PDF, Markdown (.md), JSON
        </p>
      </div>

      {/* Upload Progress */}
      {progress !== null && (
        <div className="mt-4">
          <div className="flex justify-between mb-1">
            <span className="text-sm font-medium text-blue-700">Uploading...</span>
            <span className="text-sm text-blue-700">{progress}%</span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2.5">
            <div
              className="bg-blue-600 h-2.5 rounded-full"
              style={{ width: `${progress}%` }}
            ></div>
          </div>
        </div>
      )}
    </div>
  );
}
