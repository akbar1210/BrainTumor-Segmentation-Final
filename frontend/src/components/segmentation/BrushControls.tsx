
import type {
  SegmentationTool,
} from "../../types/segmentationWorkspace";

interface BrushControlsProps {
  activeTool: SegmentationTool;
  onToolChange: (tool: SegmentationTool) => void;
  brushSize: number;
  onBrushSizeChange: (size: number) => void;
  activeClass: number;
  onClassChange: (classId: number) => void;
}

const classes = [
  { id: 1, label: "Glioma", color: "#ef4444" },
  { id: 2, label: "Meningioma", color: "#22c55e" },
  { id: 3, label: "Pituitary", color: "#3b82f6" },
];

export default function BrushControls({
  activeTool,
  onToolChange,
  brushSize,
  onBrushSizeChange,
  activeClass,
  onClassChange,
}: BrushControlsProps) {
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-lg border border-gray-200 bg-white p-4 dark:border-gray-700 dark:bg-gray-900">
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => onToolChange("brush")}
          className={`rounded px-3 py-2 text-sm ${
            activeTool === "brush"
              ? "bg-blue-600 text-white"
              : "bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-200"
          }`}
        >
          Brush
        </button>

        <button
          type="button"
          onClick={() => onToolChange("eraser")}
          className={`rounded px-3 py-2 text-sm ${
            activeTool === "eraser"
              ? "bg-blue-600 text-white"
              : "bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-200"
          }`}
        >
          Eraser
        </button>

        <button
          type="button"
          onClick={() => onToolChange("pan")}
          className={`rounded px-3 py-2 text-sm ${
            activeTool === "pan"
              ? "bg-blue-600 text-white"
              : "bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-200"
          }`}
        >
          Pan
        </button>
      </div>

      <div className="min-w-40 flex-1">
        <label className="mb-1 block text-sm font-medium">
          Brush size: {brushSize}px
        </label>

        <input
          type="range"
          min={1}
          max={50}
          value={brushSize}
          onChange={(event) =>
            onBrushSizeChange(Number(event.target.value))
          }
          className="w-full"
          disabled={activeTool === "pan"}
        />
      </div>

      <div>
        <label className="mb-1 block text-sm font-medium">
          Tumor class
        </label>

        <select
          value={activeClass}
          onChange={(event) =>
            onClassChange(Number(event.target.value))
          }
          disabled={activeTool !== "brush"}
          className="rounded border border-gray-300 bg-white px-3 py-2 text-sm dark:border-gray-700 dark:bg-gray-800"
        >
          {classes.map((item) => (
            <option key={item.id} value={item.id}>
              {item.label}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
