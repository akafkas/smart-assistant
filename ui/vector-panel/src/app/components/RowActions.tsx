type Props = {
  onEdit: () => void;
  onDelete: () => void;
};

/** Edit and delete buttons of one row. */
export default function RowActions({ onEdit, onDelete }: Props) {
  return (
    <div className="flex justify-center space-x-2">
      <button
        onClick={onEdit}
        className="text-blue-600 p-1 rounded hover:bg-blue-100 transition-colors"
        title="Edit"
      >
        ✏️
      </button>
      <button
        onClick={onDelete}
        className="text-red-600 p-1 rounded hover:bg-red-100 transition-colors"
        title="Delete"
      >
        🗑️
      </button>
    </div>
  );
}
