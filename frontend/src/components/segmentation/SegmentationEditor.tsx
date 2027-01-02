
import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import type {
  ChangeEvent,
  PointerEvent as ReactPointerEvent,
} from "react";

import {
  Brush,
  Eraser,
  Hand,
  Undo2,
  Redo2,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Save,
  X,
  WandSparkles,
  Layers,
  LoaderCircle,
  Pentagon,
  Check,
  Trash2,
  MousePointer2,
  Plus,
  FileJson,
  Upload,
  Download,
} from "lucide-react";

import {
  semanticMaskToGeoJSON,
  downloadGeoJSON,
  readGeoJSONFile,
} from "../../utils/segmentationGeoJson";

/* =========================================================
   TYPES
========================================================= */

type TumorClass = 1 | 2 | 3;

type MaskBuffer = Uint8Array<ArrayBuffer>;

type EditorTool =
  | "brush"
  | "eraser"
  | "pan"
  | "polygon";

type RefinementOperation =
  | "opening"
  | "closing"
  | "smoothing"
  | "fill-holes"
  | "remove-small";

type EditorMode = "refinement" | "polygon";

interface Point {
  x: number;
  y: number;
}

interface ClassStatistic {
  class_id: number;
  class_name: string;
  pixel_count: number;
  percentage: number;
}

interface SegmentationStatistics {
  [key: string]: unknown;

  classes: ClassStatistic[];
  image_width: number;
  image_height: number;
  class_count: number;
  class_id_range: [number, number];
  label_schema: "with_background" | "binary_foreground";
  source_label_schema: "with_background" | "binary_foreground";
  class_mapping: Record<string, string>;

  refinement: {
    format: "semantic_mask" | "binary_foreground";
    pixel_encoding: "grayscale_class_id";
    class_ids: number[];
  };
}

interface SegmentationEditorProps {
  imageUrl: string;
  initialMaskBase64?: string | null;
  title?: string;
  initialTool?: EditorTool;
  /** Use binary foreground labels for Attention U-Net masks. */
  maskSchema?: "semantic" | "binary_foreground";

  onSave: (
    maskBase64: string,
    statistics: SegmentationStatistics,
  ) => Promise<void>;

  onClose: () => void;
}

/* =========================================================
   CONSTANTS
========================================================= */

const CLASS_INFO: Record<
  TumorClass,
  {
    name: string;
    color: string;
    rgb: [number, number, number];
  }
> = {
  1: {
    name: "Glioma",
    color: "#ef4444",
    rgb: [239, 68, 68],
  },
  2: {
    name: "Meningioma",
    color: "#3b82f6",
    rgb: [59, 130, 246],
  },
  3: {
    name: "Pituitary",
    color: "#22c55e",
    rgb: [34, 197, 94],
  },
};

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 4;
const MAX_HISTORY = 40;

const DEFAULT_BRUSH_SIZE = 12;

const POLYGON_MIN_POINTS = 3;
const POLYGON_VERTEX_RADIUS = 14;

/* =========================================================
   BASE UTILITIES
========================================================= */

function normalizeBase64(value: string): string {
  const commaIndex = value.indexOf(",");

  return value.startsWith("data:")
    ? value.slice(commaIndex + 1)
    : value;
}

function masksEqual(
  first: MaskBuffer,
  second: MaskBuffer,
): boolean {
  if (first.length !== second.length) {
    return false;
  }

  for (let i = 0; i < first.length; i += 1) {
    if (first[i] !== second[i]) {
      return false;
    }
  }

  return true;
}

function calculateStatistics(
  mask: MaskBuffer,
  width: number,
  height: number,
  maskSchema: "semantic" | "binary_foreground" = "semantic",
): SegmentationStatistics {
  const counts = [0, 0, 0, 0];

  for (let i = 0; i < mask.length; i += 1) {
    const classId = mask[i];
    if (classId >= 0 && classId <= 3) counts[classId] += 1;
  }

  const totalPixels = mask.length;
  const labels = maskSchema === "binary_foreground"
    ? [
        { class_id: 0, class_name: "Background" },
        { class_id: 1, class_name: "Tumor foreground (binary)" },
      ]
    : [
        { class_id: 0, class_name: "Background" },
        { class_id: 1, class_name: "Glioma" },
        { class_id: 2, class_name: "Meningioma" },
        { class_id: 3, class_name: "Pituitary" },
      ];

  const classes: ClassStatistic[] = labels.map(({ class_id, class_name }) => ({
    class_id,
    class_name,
    pixel_count: counts[class_id],
    percentage: totalPixels > 0
      ? (counts[class_id] / totalPixels) * 100
      : 0,
  }));

  const classMapping = Object.fromEntries(
    labels.map(({ class_id, class_name }) => [String(class_id), class_name]),
  );

  return {
    classes,
    image_width: width,
    image_height: height,
    class_count: labels.length,
    class_id_range: [0, maskSchema === "binary_foreground" ? 1 : 3],
    label_schema: maskSchema === "binary_foreground"
      ? "binary_foreground"
      : "with_background",
    source_label_schema: maskSchema === "binary_foreground"
      ? "binary_foreground"
      : "with_background",
    class_mapping: classMapping,
    refinement: {
      format: maskSchema === "binary_foreground"
        ? "binary_foreground"
        : "semantic_mask",
      pixel_encoding: "grayscale_class_id",
      class_ids: labels.map(({ class_id }) => class_id),
    },
  };
}

function loadImage(
  source: string,
): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();

    image.onload = () => resolve(image);

    image.onerror = () => {
      reject(new Error("Gagal memuat gambar MRI."));
    };

    image.src = source;
  });
}

function loadMaskFromBase64(
  base64: string,
  width: number,
  height: number,
): Promise<MaskBuffer> {
  return new Promise((resolve, reject) => {
    const image = new Image();

    image.onload = () => {
      try {
        const canvas = document.createElement("canvas");

        canvas.width = width;
        canvas.height = height;

        const context = canvas.getContext("2d", {
          willReadFrequently: true,
        });

        if (!context) {
          throw new Error("Canvas tidak tersedia.");
        }

        // Mask berisi ID kelas kategorikal, bukan foto kontinu.
        // Hindari interpolasi yang dapat menciptakan ID kelas baru.
        context.imageSmoothingEnabled = false;
        context.drawImage(image, 0, 0, width, height);

        const imageData = context.getImageData(
          0,
          0,
          width,
          height,
        );

        const mask: MaskBuffer = new Uint8Array(
          width * height,
        );

        for (let i = 0; i < mask.length; i += 1) {
          const value = imageData.data[i * 4];

          mask[i] =
            value <= 3
              ? value
              : value >= 128
                ? 1
                : 0;
        }

        resolve(mask);
      } catch (error) {
        reject(error);
      }
    };

    image.onerror = () => {
      reject(new Error("Gagal membaca PNG mask."));
    };

    image.src = `data:image/png;base64,${normalizeBase64(base64)}`;
  });
}

/* =========================================================
   POLYGON GEOMETRY
========================================================= */

function distanceBetween(
  a: Point,
  b: Point,
): number {
  const dx = a.x - b.x;
  const dy = a.y - b.y;

  return Math.sqrt(dx * dx + dy * dy);
}

function calculatePolygonArea(
  points: Point[],
): number {
  if (points.length < 3) return 0;

  let area = 0;

  for (let i = 0; i < points.length; i += 1) {
    const current = points[i];
    const next = points[(i + 1) % points.length];

    area +=
      current.x * next.y -
      next.x * current.y;
  }

  return Math.abs(area) / 2;
}

function orientation(
  a: Point,
  b: Point,
  c: Point,
): number {
  return (
    (b.y - a.y) * (c.x - b.x) -
    (b.x - a.x) * (c.y - b.y)
  );
}

function onSegment(
  a: Point,
  b: Point,
  c: Point,
): boolean {
  return (
    b.x <= Math.max(a.x, c.x) &&
    b.x >= Math.min(a.x, c.x) &&
    b.y <= Math.max(a.y, c.y) &&
    b.y >= Math.min(a.y, c.y)
  );
}

function segmentsIntersect(
  p1: Point,
  q1: Point,
  p2: Point,
  q2: Point,
): boolean {
  const o1 = orientation(p1, q1, p2);
  const o2 = orientation(p1, q1, q2);
  const o3 = orientation(p2, q2, p1);
  const o4 = orientation(p2, q2, q1);

  if (
    ((o1 > 0 && o2 < 0) ||
      (o1 < 0 && o2 > 0)) &&
    ((o3 > 0 && o4 < 0) ||
      (o3 < 0 && o4 > 0))
  ) {
    return true;
  }

  const epsilon = 0.000001;

  if (
    Math.abs(o1) < epsilon &&
    onSegment(p1, p2, q1)
  ) {
    return true;
  }

  if (
    Math.abs(o2) < epsilon &&
    onSegment(p1, q2, q1)
  ) {
    return true;
  }

  if (
    Math.abs(o3) < epsilon &&
    onSegment(p2, p1, q2)
  ) {
    return true;
  }

  if (
    Math.abs(o4) < epsilon &&
    onSegment(p2, q1, q2)
  ) {
    return true;
  }

  return false;
}

function hasSelfIntersection(
  points: Point[],
): boolean {
  const count = points.length;

  if (count < 4) return false;

  for (let i = 0; i < count; i += 1) {
    const a1 = points[i];
    const a2 = points[(i + 1) % count];

    for (let j = i + 1; j < count; j += 1) {
      const adjacent =
        j === i ||
        j === i + 1 ||
        (i === 0 && j === count - 1);

      if (adjacent) continue;

      const b1 = points[j];
      const b2 = points[(j + 1) % count];

      if (segmentsIntersect(a1, a2, b1, b2)) {
        return true;
      }
    }
  }

  return false;
}

function validatePolygon(
  points: Point[],
  width: number,
  height: number,
): string | null {
  if (points.length < POLYGON_MIN_POINTS) {
    return "Polygon harus memiliki minimal 3 titik.";
  }

  const distinct = new Set(
    points.map(
      (point) =>
        `${point.x.toFixed(3)},${point.y.toFixed(3)}`,
    ),
  );

  if (distinct.size < POLYGON_MIN_POINTS) {
    return "Polygon harus memiliki minimal 3 titik berbeda.";
  }

  for (const point of points) {
    if (
      !Number.isFinite(point.x) ||
      !Number.isFinite(point.y) ||
      point.x < 0 ||
      point.y < 0 ||
      point.x >= width ||
      point.y >= height
    ) {
      return "Terdapat titik polygon di luar gambar.";
    }
  }

  if (calculatePolygonArea(points) < 1) {
    return "Luas polygon terlalu kecil.";
  }

  if (hasSelfIntersection(points)) {
    return "Polygon tidak valid karena garis saling berpotongan.";
  }

  return null;
}

function isPointInsidePolygon(
  x: number,
  y: number,
  points: Point[],
): boolean {
  let inside = false;

  for (
    let i = 0, j = points.length - 1;
    i < points.length;
    j = i, i += 1
  ) {
    const xi = points[i].x;
    const yi = points[i].y;

    const xj = points[j].x;
    const yj = points[j].y;

    const intersects =
      yi > y !== yj > y &&
      x <
        ((xj - xi) * (y - yi)) /
          (yj - yi) +
          xi;

    if (intersects) {
      inside = !inside;
    }
  }

  return inside;
}

function rasterizePolygon(
  originalMask: MaskBuffer,
  width: number,
  height: number,
  points: Point[],
  classId: TumorClass,
): MaskBuffer {
  const result: MaskBuffer = originalMask.slice();

  const minX = Math.max(
    0,
    Math.floor(Math.min(...points.map((p) => p.x))),
  );

  const maxX = Math.min(
    width - 1,
    Math.ceil(Math.max(...points.map((p) => p.x))),
  );

  const minY = Math.max(
    0,
    Math.floor(Math.min(...points.map((p) => p.y))),
  );

  const maxY = Math.min(
    height - 1,
    Math.ceil(Math.max(...points.map((p) => p.y))),
  );

  for (let y = minY; y <= maxY; y += 1) {
    for (let x = minX; x <= maxX; x += 1) {
      if (
        isPointInsidePolygon(
          x + 0.5,
          y + 0.5,
          points,
        )
      ) {
        result[y * width + x] = classId;
      }
    }
  }

  return result;
}

/* =========================================================
   GEOJSON IMPORT HELPERS
========================================================= */

function pointInsideRing(
  x: number,
  y: number,
  ring: number[][],
): boolean {
  let inside = false;

  for (
    let i = 0, j = ring.length - 1;
    i < ring.length;
    j = i, i += 1
  ) {
    const xi = ring[i][0];
    const yi = ring[i][1];

    const xj = ring[j][0];
    const yj = ring[j][1];

    const intersects =
      yi > y !== yj > y &&
      x <
        ((xj - xi) * (y - yi)) /
          (yj - yi) +
          xi;

    if (intersects) {
      inside = !inside;
    }
  }

  return inside;
}

function pointInsideGeoJSONPolygon(
  x: number,
  y: number,
  rings: number[][][],
): boolean {
  if (!rings.length || !pointInsideRing(x, y, rings[0])) {
    return false;
  }

  // Ring pertama adalah outer ring.
  // Ring berikutnya merupakan lubang (holes).
  for (let i = 1; i < rings.length; i += 1) {
    if (pointInsideRing(x, y, rings[i])) {
      return false;
    }
  }

  return true;
}

function validateGeoJSONCoordinates(
  rings: number[][][],
  width: number,
  height: number,
): void {
  if (!Array.isArray(rings) || rings.length === 0) {
    throw new Error("Polygon GeoJSON tidak memiliki ring.");
  }

  for (const ring of rings) {
    if (!Array.isArray(ring) || ring.length < 4) {
      throw new Error("Ring GeoJSON harus memiliki minimal 4 koordinat.");
    }

    for (const coordinate of ring) {
      if (
        !Array.isArray(coordinate) ||
        coordinate.length < 2
      ) {
        throw new Error("Koordinat GeoJSON tidak valid.");
      }

      const [x, y] = coordinate;

      if (
        !Number.isFinite(x) ||
        !Number.isFinite(y) ||
        x < 0 ||
        y < 0 ||
        x > width ||
        y > height
      ) {
        throw new Error(
          "GeoJSON memiliki koordinat di luar dimensi gambar MRI.",
        );
      }
    }

    const first = ring[0];
    const last = ring[ring.length - 1];

    if (
      first[0] !== last[0] ||
      first[1] !== last[1]
    ) {
      throw new Error(
        "Ring GeoJSON harus tertutup: titik pertama dan terakhir harus sama.",
      );
    }
  }
}

/* =========================================================
   MASK REFINEMENT
========================================================= */

function binaryMorphology(
  source: MaskBuffer,
  width: number,
  height: number,
  targetClass: number,
  operation: "dilate" | "erode",
): MaskBuffer {
  const output: MaskBuffer = new Uint8Array(
    source.length,
  );

  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let selected = 0;
      let total = 0;

      for (let dy = -1; dy <= 1; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          const nx = x + dx;
          const ny = y + dy;

          if (
            nx < 0 ||
            ny < 0 ||
            nx >= width ||
            ny >= height
          ) {
            if (operation === "erode") {
              total += 1;
            }

            continue;
          }

          total += 1;

          if (
            source[ny * width + nx] === targetClass
          ) {
            selected += 1;
          }
        }
      }

      const index = y * width + x;

      output[index] =
        operation === "dilate"
          ? selected > 0
            ? 1
            : 0
          : selected === total
            ? 1
            : 0;
    }
  }

  return output;
}

function applyMorphology(
  mask: MaskBuffer,
  width: number,
  height: number,
  targetClass: TumorClass,
  operation: "opening" | "closing",
): MaskBuffer {
  const firstOperation =
    operation === "opening" ? "erode" : "dilate";

  const secondOperation =
    operation === "opening" ? "dilate" : "erode";

  const firstPass = binaryMorphology(
    mask,
    width,
    height,
    targetClass,
    firstOperation,
  );

  const secondPass = binaryMorphology(
    firstPass,
    width,
    height,
    1,
    secondOperation,
  );

  const output: MaskBuffer = mask.slice();

  for (let i = 0; i < mask.length; i += 1) {
    if (
      mask[i] === targetClass ||
      mask[i] === 0
    ) {
      output[i] = secondPass[i]
        ? targetClass
        : 0;
    }
  }

  return output;
}

function removeSmallComponents(
  mask: MaskBuffer,
  width: number,
  height: number,
  targetClass: TumorClass,
  minimumArea: number,
): MaskBuffer {
  const output: MaskBuffer = mask.slice();

  const visited = new Uint8Array(mask.length);
  const queue = new Int32Array(mask.length);

  const neighbors = [
    [-1, -1],
    [0, -1],
    [1, -1],
    [-1, 0],
    [1, 0],
    [-1, 1],
    [0, 1],
    [1, 1],
  ];

  for (let start = 0; start < mask.length; start += 1) {
    if (
      visited[start] ||
      mask[start] !== targetClass
    ) {
      continue;
    }

    let head = 0;
    let tail = 0;

    queue[tail] = start;
    tail += 1;

    visited[start] = 1;

    while (head < tail) {
      const current = queue[head];
      head += 1;

      const x = current % width;
      const y = Math.floor(current / width);

      for (const [dx, dy] of neighbors) {
        const nx = x + dx;
        const ny = y + dy;

        if (
          nx < 0 ||
          ny < 0 ||
          nx >= width ||
          ny >= height
        ) {
          continue;
        }

        const next = ny * width + nx;

        if (
          !visited[next] &&
          mask[next] === targetClass
        ) {
          visited[next] = 1;
          queue[tail] = next;
          tail += 1;
        }
      }
    }

    if (tail < minimumArea) {
      for (let i = 0; i < tail; i += 1) {
        output[queue[i]] = 0;
      }
    }
  }

  return output;
}

function fillEnclosedHoles(
  mask: MaskBuffer,
  width: number,
  height: number,
  targetClass: TumorClass,
): MaskBuffer {
  const output = mask.slice();
  const visited = new Uint8Array(mask.length);
  const queue = new Int32Array(mask.length);

  for (let start = 0; start < mask.length; start += 1) {
    if (visited[start] || mask[start] !== 0) continue;

    let head = 0;
    let tail = 0;
    let touchesBorder = false;
    queue[tail++] = start;
    visited[start] = 1;

    while (head < tail) {
      const current = queue[head++];
      const x = current % width;
      const y = Math.floor(current / width);

      if (x === 0 || y === 0 || x === width - 1 || y === height - 1) {
        touchesBorder = true;
      }

      const neighbors = [
        current - 1,
        current + 1,
        current - width,
        current + width,
      ];

      for (const next of neighbors) {
        if (next < 0 || next >= mask.length || visited[next]) continue;
        const nx = next % width;
        const ny = Math.floor(next / width);
        if (Math.abs(nx - x) + Math.abs(ny - y) !== 1) continue;
        if (mask[next] !== 0) continue;
        visited[next] = 1;
        queue[tail++] = next;
      }
    }

    if (!touchesBorder) {
      for (let index = 0; index < tail; index += 1) {
        output[queue[index]] = targetClass;
      }
    }
  }

  return output;
}

function applyMajoritySmoothing(
  mask: MaskBuffer,
  width: number,
  height: number,
  targetClass: TumorClass,
): MaskBuffer {
  const output: MaskBuffer = mask.slice();

  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const index = y * width + x;
      const current = mask[index];

      if (
        current !== targetClass &&
        current !== 0
      ) {
        continue;
      }

      let targetCount = 0;
      let backgroundCount = 0;

      for (let dy = -1; dy <= 1; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          if (dx === 0 && dy === 0) {
            continue;
          }

          const nx = x + dx;
          const ny = y + dy;

          if (
            nx < 0 ||
            ny < 0 ||
            nx >= width ||
            ny >= height
          ) {
            continue;
          }

          const value = mask[ny * width + nx];

          if (value === targetClass) {
            targetCount += 1;
          } else if (value === 0) {
            backgroundCount += 1;
          }
        }
      }

      if (targetCount > backgroundCount) {
        output[index] = targetClass;
      } else if (backgroundCount > targetCount) {
        output[index] = 0;
      }
    }
  }

  return output;
}

/* =========================================================
   SEGMENTATION EDITOR
========================================================= */

export default function SegmentationEditor({
  imageUrl,
  initialMaskBase64,
  title = "Segmentation Editor",
  initialTool = "brush",
  maskSchema = "semantic",
  onSave,
  onClose,
}: SegmentationEditorProps) {
  const imageCanvasRef = useRef<HTMLCanvasElement>(null);
  const maskCanvasRef = useRef<HTMLCanvasElement>(null);

  const geoJSONInputRef = useRef<HTMLInputElement>(null);

  const imageRef = useRef<HTMLImageElement | null>(null);

  const maskRef = useRef<MaskBuffer>(
    new Uint8Array(0),
  );

  const historyRef = useRef<MaskBuffer[]>([]);
  const historyIndexRef = useRef(0);

  const pointerDownRef = useRef(false);
  const lastPointRef = useRef<Point | null>(null);
  const panStartRef = useRef<Point | null>(null);
  const beforeStrokeRef = useRef<MaskBuffer | null>(null);

  const draggingVertexRef = useRef<number | null>(null);

  const [imageWidth, setImageWidth] = useState(0);
  const [imageHeight, setImageHeight] = useState(0);

  const [selectedClass, setSelectedClass] =
    useState<TumorClass>(1);

  // Binary masks must always use foreground class ID 1.
  const activeClassId: TumorClass =
    maskSchema === "binary_foreground" ? 1 : selectedClass;

  const [tool, setTool] = useState<EditorTool>(initialTool);
  const [editorMode, setEditorMode] = useState<EditorMode>(
    initialTool === "polygon" ? "polygon" : "refinement",
  );

  const [brushSize, setBrushSize] =
    useState(DEFAULT_BRUSH_SIZE);

  const [opacity, setOpacity] = useState(0.55);
  const [zoom, setZoom] = useState(1);

  const [pan, setPan] = useState<Point>({
    x: 0,
    y: 0,
  });

  const [minimumArea, setMinimumArea] = useState(20);

  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [historyPosition, setHistoryPosition] = useState(0);
  const [historyLength, setHistoryLength] = useState(1);

  const [statistics, setStatistics] =
    useState<SegmentationStatistics | null>(null);

  const [polygonPoints, setPolygonPoints] =
    useState<Point[]>([]);

  const [polygonClosed, setPolygonClosed] =
    useState(false);

  const [selectedVertexIndex, setSelectedVertexIndex] =
    useState<number | null>(null);

  const [polygonMessage, setPolygonMessage] =
    useState("");

  const [geoJSONBusy, setGeoJSONBusy] = useState(false);
  const [geoJSONMessage, setGeoJSONMessage] = useState("");
  const [geoJSONMessageType, setGeoJSONMessageType] =
    useState<"success" | "error">("success");

  const canUndo = historyPosition > 0;
  const canRedo = historyPosition < historyLength - 1;

  const currentClassInfo = maskSchema === "binary_foreground"
    ? {
        name: "Tumor foreground (binary)",
        color: "#f59e0b",
        rgb: [245, 158, 11] as [number, number, number],
      }
    : CLASS_INFO[selectedClass];

  const refresh = useCallback(() => {
    setRevision((value) => value + 1);
  }, []);

  /* =========================================================
     HISTORY
  ========================================================= */

  const commitHistory = useCallback(() => {
    const current = maskRef.current.slice();

    const currentHistory = historyRef.current;
    const currentIndex = historyIndexRef.current;

    const previous = currentHistory[currentIndex];

    if (previous && masksEqual(previous, current)) {
      return;
    }

    const nextHistory = currentHistory.slice(
      0,
      currentIndex + 1,
    );

    nextHistory.push(current);

    if (nextHistory.length > MAX_HISTORY) {
      nextHistory.shift();
    }

    historyRef.current = nextHistory;
    historyIndexRef.current = nextHistory.length - 1;

    setHistoryPosition(historyIndexRef.current);
    setHistoryLength(nextHistory.length);
  }, []);

  const undo = useCallback(() => {
    if (!canUndo || loading || saving) return;

    const nextIndex = historyIndexRef.current - 1;
    const snapshot = historyRef.current[nextIndex];

    if (!snapshot) return;

    maskRef.current = snapshot.slice();

    historyIndexRef.current = nextIndex;

    setHistoryPosition(nextIndex);

    refresh();
  }, [canUndo, loading, saving, refresh]);

  const redo = useCallback(() => {
    if (!canRedo || loading || saving) return;

    const nextIndex = historyIndexRef.current + 1;
    const snapshot = historyRef.current[nextIndex];

    if (!snapshot) return;

    maskRef.current = snapshot.slice();

    historyIndexRef.current = nextIndex;

    setHistoryPosition(nextIndex);

    refresh();
  }, [canRedo, loading, saving, refresh]);

  /* =========================================================
     LOAD IMAGE AND MASK
  ========================================================= */

  useEffect(() => {
    let cancelled = false;

    async function initialize() {
      setLoading(true);
      setError("");

      try {
        const image = await loadImage(imageUrl);

        if (cancelled) return;

        const width = image.naturalWidth;
        const height = image.naturalHeight;

        if (!width || !height) {
          throw new Error(
            "Dimensi gambar MRI tidak valid.",
          );
        }

        imageRef.current = image;

        let mask: MaskBuffer = new Uint8Array(
          width * height,
        );

        if (initialMaskBase64) {
          mask = await loadMaskFromBase64(
            initialMaskBase64,
            width,
            height,
          );
        }

        if (cancelled) return;

        maskRef.current = mask;

        historyRef.current = [mask.slice()];
        historyIndexRef.current = 0;

        setHistoryPosition(0);
        setHistoryLength(1);

        setImageWidth(width);
        setImageHeight(height);

        setZoom(1);
        setPan({ x: 0, y: 0 });

        setPolygonPoints([]);
        setPolygonClosed(false);
        setSelectedVertexIndex(null);
        setPolygonMessage("");

        draggingVertexRef.current = null;

        setStatistics(
          calculateStatistics(mask, width, height, maskSchema),
        );

        setRevision((value) => value + 1);
      } catch (loadError) {
        if (!cancelled) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Gagal memuat editor.",
          );
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void initialize();

    return () => {
      cancelled = true;
    };
  }, [imageUrl, initialMaskBase64, maskSchema]);

  /* =========================================================
     DRAW IMAGE AND MASK
  ========================================================= */

  useEffect(() => {
    if (
      !imageWidth ||
      !imageHeight ||
      !imageRef.current
    ) {
      return;
    }

    const imageCanvas = imageCanvasRef.current;
    const maskCanvas = maskCanvasRef.current;

    const imageContext = imageCanvas?.getContext("2d");
    const maskContext = maskCanvas?.getContext("2d");

    if (
      !imageCanvas ||
      !maskCanvas ||
      !imageContext ||
      !maskContext
    ) {
      return;
    }

    imageCanvas.width = imageWidth;
    imageCanvas.height = imageHeight;

    maskCanvas.width = imageWidth;
    maskCanvas.height = imageHeight;

    imageContext.clearRect(
      0,
      0,
      imageWidth,
      imageHeight,
    );

    // MRI asli hanya digambar ke canvas tampilan.
    // Semua operasi editing dilakukan pada maskRef.
    imageContext.drawImage(
      imageRef.current,
      0,
      0,
      imageWidth,
      imageHeight,
    );

    const imageData = maskContext.createImageData(
      imageWidth,
      imageHeight,
    );

    const mask = maskRef.current;

    for (let i = 0; i < mask.length; i += 1) {
      const classId = mask[i];

      if (classId === 0) continue;

      const classInfo =
        CLASS_INFO[classId as TumorClass];

      if (!classInfo) continue;

      const offset = i * 4;

      imageData.data[offset] = classInfo.rgb[0];
      imageData.data[offset + 1] = classInfo.rgb[1];
      imageData.data[offset + 2] = classInfo.rgb[2];

      imageData.data[offset + 3] = Math.round(
        opacity * 255,
      );
    }

    maskContext.clearRect(
      0,
      0,
      imageWidth,
      imageHeight,
    );

    maskContext.putImageData(imageData, 0, 0);

    setStatistics(
      calculateStatistics(
        mask,
        imageWidth,
        imageHeight,
        maskSchema,
      ),
    );
  }, [
    imageWidth,
    imageHeight,
    opacity,
    revision,
    maskSchema,
  ]);

  /* =========================================================
     CANVAS COORDINATES
  ========================================================= */

  const getCanvasPoint = useCallback(
    (
      event: ReactPointerEvent<HTMLCanvasElement>,
    ): Point | null => {
      const canvas = maskCanvasRef.current;

      if (!canvas) return null;

      const bounds = canvas.getBoundingClientRect();

      if (!bounds.width || !bounds.height) {
        return null;
      }

      const x =
        ((event.clientX - bounds.left) / bounds.width) *
        imageWidth;

      const y =
        ((event.clientY - bounds.top) / bounds.height) *
        imageHeight;

      return {
        x: Math.max(0, Math.min(imageWidth - 1, x)),
        y: Math.max(0, Math.min(imageHeight - 1, y)),
      };
    },
    [imageWidth, imageHeight],
  );

  /* =========================================================
     BRUSH AND ERASER
  ========================================================= */

  const paintLine = useCallback(
    (from: Point, to: Point) => {
      const mask = maskRef.current;

      if (!mask.length) return;

      const radius = Math.max(1, brushSize / 2);

      const dx = to.x - from.x;
      const dy = to.y - from.y;

      const distance = Math.sqrt(dx * dx + dy * dy);

      const steps = Math.max(
        1,
        Math.ceil(distance / Math.max(1, radius * 0.4)),
      );

      for (let step = 0; step <= steps; step += 1) {
        const t = step / steps;

        const centerX = from.x + dx * t;
        const centerY = from.y + dy * t;

        const minX = Math.max(
          0,
          Math.floor(centerX - radius),
        );

        const maxX = Math.min(
          imageWidth - 1,
          Math.ceil(centerX + radius),
        );

        const minY = Math.max(
          0,
          Math.floor(centerY - radius),
        );

        const maxY = Math.min(
          imageHeight - 1,
          Math.ceil(centerY + radius),
        );

        for (let y = minY; y <= maxY; y += 1) {
          for (let x = minX; x <= maxX; x += 1) {
            const distanceX = x - centerX;
            const distanceY = y - centerY;

            if (
              distanceX * distanceX +
                distanceY * distanceY <=
              radius * radius
            ) {
              const index = y * imageWidth + x;

              mask[index] =
                tool === "eraser" ? 0 : activeClassId;
            }
          }
        }
      }

      refresh();
    },
    [
      brushSize,
      imageWidth,
      imageHeight,
      refresh,
      activeClassId,
      tool,
      maskSchema,
    ],
  );

  /* =========================================================
     POLYGON INTERACTION
  ========================================================= */

  const findNearestVertex = useCallback(
    (point: Point): number | null => {
      let nearestIndex: number | null = null;
      let nearestDistance = POLYGON_VERTEX_RADIUS / zoom;

      for (let i = 0; i < polygonPoints.length; i += 1) {
        const distance = distanceBetween(
          point,
          polygonPoints[i],
        );

        if (distance <= nearestDistance) {
          nearestDistance = distance;
          nearestIndex = i;
        }
      }

      return nearestIndex;
    },
    [polygonPoints, zoom],
  );

  const finishPolygon = useCallback(() => {
    if (polygonClosed) return;

    const validation = validatePolygon(
      polygonPoints,
      imageWidth,
      imageHeight,
    );

    if (validation) {
      setPolygonMessage(validation);
      return;
    }

    setPolygonClosed(true);
    setSelectedVertexIndex(null);
    draggingVertexRef.current = null;

    setPolygonMessage(
      "Polygon selesai. Kamu dapat menggeser titik sebelum menerapkan mask.",
    );
  }, [
    polygonClosed,
    polygonPoints,
    imageWidth,
    imageHeight,
  ]);

  const addPolygonPoint = useCallback(
    (point: Point) => {
      if (polygonClosed) return;

      setPolygonPoints((current) => {
        if (
          current.length > 0 &&
          distanceBetween(
            current[current.length - 1],
            point,
          ) < 2
        ) {
          return current;
        }

        return [...current, point];
      });

      setPolygonMessage("");
    },
    [polygonClosed],
  );

  const handlePolygonPointerDown = (
    point: Point,
    event: ReactPointerEvent<HTMLCanvasElement>,
  ) => {
    if (!polygonClosed) {
      if (polygonPoints.length >= POLYGON_MIN_POINTS) {
        const firstPoint = polygonPoints[0];

        const closeDistance =
          POLYGON_VERTEX_RADIUS / zoom;

        if (
          distanceBetween(point, firstPoint) <=
          closeDistance
        ) {
          finishPolygon();
          return;
        }
      }

      addPolygonPoint(point);
      return;
    }

    const nearest = findNearestVertex(point);

    if (nearest !== null) {
      setSelectedVertexIndex(nearest);
      draggingVertexRef.current = nearest;

      event.currentTarget.setPointerCapture(
        event.pointerId,
      );

      return;
    }

    // Clicking close to an edge inserts a new vertex into the
    // currently closed polygon. This keeps the polygon editor
    // useful after the initial contour has been completed.
    let nearestEdge = -1;
    let nearestEdgeDistance = POLYGON_VERTEX_RADIUS / zoom;

    for (let index = 0; index < polygonPoints.length; index += 1) {
      const start = polygonPoints[index];
      const end = polygonPoints[(index + 1) % polygonPoints.length];
      const dx = end.x - start.x;
      const dy = end.y - start.y;
      const lengthSquared = dx * dx + dy * dy;
      const projection = lengthSquared > 0
        ? Math.max(0, Math.min(1, (
            (point.x - start.x) * dx +
            (point.y - start.y) * dy
          ) / lengthSquared))
        : 0;
      const projected = {
        x: start.x + projection * dx,
        y: start.y + projection * dy,
      };
      const edgeDistance = distanceBetween(point, projected);

      if (edgeDistance < nearestEdgeDistance) {
        nearestEdgeDistance = edgeDistance;
        nearestEdge = index;
      }
    }

    if (nearestEdge >= 0) {
      const insertedIndex = nearestEdge + 1;
      setPolygonPoints((current) => [
        ...current.slice(0, insertedIndex),
        point,
        ...current.slice(insertedIndex),
      ]);
      setSelectedVertexIndex(insertedIndex);
      setPolygonMessage("Vertex baru ditambahkan. Geser titik untuk menyesuaikan kontur.");
      return;
    }

    setSelectedVertexIndex(null);
    setPolygonMessage(
      "Klik vertex untuk memindahkan, atau klik dekat garis kontur untuk menambahkan vertex.",
    );
  };

  const handlePolygonPointerMove = (
    point: Point,
  ) => {
    const index = draggingVertexRef.current;

    if (index === null) return;

    setPolygonPoints((current) =>
      current.map((vertex, vertexIndex) =>
        vertexIndex === index ? point : vertex,
      ),
    );
  };

  const cancelPolygon = () => {
    setPolygonPoints([]);
    setPolygonClosed(false);
    setSelectedVertexIndex(null);
    setPolygonMessage("");

    draggingVertexRef.current = null;
  };

  const removeLastPolygonPoint = () => {
    if (polygonClosed) return;

    setPolygonPoints((current) => current.slice(0, -1));
    setPolygonMessage("");
  };

  const removeSelectedVertex = () => {
    if (
      selectedVertexIndex === null ||
      !polygonClosed
    ) {
      return;
    }

    if (polygonPoints.length <= POLYGON_MIN_POINTS) {
      setPolygonMessage(
        "Polygon harus memiliki minimal 3 titik.",
      );
      return;
    }

    setPolygonPoints((current) =>
      current.filter(
        (_, index) => index !== selectedVertexIndex,
      ),
    );

    setSelectedVertexIndex(null);

    setPolygonMessage(
      "Vertex dihapus. Periksa kembali bentuk polygon sebelum menerapkan mask.",
    );
  };

  const applyPolygon = () => {
    if (!polygonClosed) {
      setPolygonMessage(
        "Selesaikan polygon terlebih dahulu.",
      );
      return;
    }

    const validation = validatePolygon(
      polygonPoints,
      imageWidth,
      imageHeight,
    );

    if (validation) {
      setPolygonMessage(validation);
      return;
    }

    const next = rasterizePolygon(
      maskRef.current,
      imageWidth,
      imageHeight,
      polygonPoints,
      activeClassId,
    );

    if (masksEqual(maskRef.current, next)) {
      setPolygonMessage(
        "Polygon tidak menghasilkan perubahan pada mask.",
      );
      return;
    }

    maskRef.current = next;

    commitHistory();
    refresh();

    setPolygonPoints([]);
    setPolygonClosed(false);
    setSelectedVertexIndex(null);

    draggingVertexRef.current = null;

    setPolygonMessage(
      `${currentClassInfo.name} berhasil diterapkan ke mask.`,
    );
  };

  const startNewPolygon = () => {
    cancelPolygon();
    setTool("polygon");
  };

  /* =========================================================
     POINTER EVENTS
  ========================================================= */

  const handlePointerDown = (
    event: ReactPointerEvent<HTMLCanvasElement>,
  ) => {
    if (loading || saving) return;

    const point = getCanvasPoint(event);

    if (!point) return;

    if (tool === "pan") {
      panStartRef.current = {
        x: event.clientX - pan.x,
        y: event.clientY - pan.y,
      };

      event.currentTarget.setPointerCapture(
        event.pointerId,
      );

      return;
    }

    if (tool === "polygon") {
      handlePolygonPointerDown(point, event);
      return;
    }

    event.currentTarget.setPointerCapture(
      event.pointerId,
    );

    pointerDownRef.current = true;

    beforeStrokeRef.current = maskRef.current.slice();
    lastPointRef.current = point;

    paintLine(point, point);
  };

  const handlePointerMove = (
    event: ReactPointerEvent<HTMLCanvasElement>,
  ) => {
    if (tool === "pan" && panStartRef.current) {
      setPan({
        x: event.clientX - panStartRef.current.x,
        y: event.clientY - panStartRef.current.y,
      });

      return;
    }

    if (tool === "polygon") {
      if (draggingVertexRef.current !== null) {
        const point = getCanvasPoint(event);

        if (point) {
          handlePolygonPointerMove(point);
        }
      }

      return;
    }

    if (
      !pointerDownRef.current ||
      !lastPointRef.current
    ) {
      return;
    }

    const point = getCanvasPoint(event);

    if (!point) return;

    paintLine(lastPointRef.current, point);
    lastPointRef.current = point;
  };

  const handlePointerUp = (
    event?: ReactPointerEvent<HTMLCanvasElement>,
  ) => {
    if (event) {
      if (
        event.currentTarget.hasPointerCapture(
          event.pointerId,
        )
      ) {
        event.currentTarget.releasePointerCapture(
          event.pointerId,
        );
      }
    }

    if (tool === "pan") {
      panStartRef.current = null;
      return;
    }

    if (tool === "polygon") {
      draggingVertexRef.current = null;
      return;
    }

    if (!pointerDownRef.current) return;

    pointerDownRef.current = false;
    lastPointRef.current = null;

    const before = beforeStrokeRef.current;

    if (
      before &&
      !masksEqual(before, maskRef.current)
    ) {
      commitHistory();
    }

    beforeStrokeRef.current = null;
  };

  /* =========================================================
     REFINEMENT OPERATIONS
  ========================================================= */

  const applyRefinement = useCallback(
    (operation: RefinementOperation) => {
      if (
        !imageWidth ||
        !imageHeight ||
        loading ||
        saving
      ) {
        return;
      }

      const current = maskRef.current;

      let next: MaskBuffer = current.slice();

      if (operation === "opening") {
        next = applyMorphology(
          current,
          imageWidth,
          imageHeight,
          activeClassId,
          "opening",
        );
      }

      if (operation === "closing") {
        next = applyMorphology(
          current,
          imageWidth,
          imageHeight,
          activeClassId,
          "closing",
        );
      }

      if (operation === "smoothing") {
        next = applyMajoritySmoothing(
          current,
          imageWidth,
          imageHeight,
          activeClassId,
        );
      }

      if (operation === "fill-holes") {
        next = fillEnclosedHoles(
          current,
          imageWidth,
          imageHeight,
          activeClassId,
        );
      }

      if (operation === "remove-small") {
        next = removeSmallComponents(
          current,
          imageWidth,
          imageHeight,
          activeClassId,
          minimumArea,
        );
      }

      if (masksEqual(current, next)) {
        return;
      }

      maskRef.current = next;

      commitHistory();
      refresh();
    },
    [
      imageWidth,
      imageHeight,
      activeClassId,
      minimumArea,
      loading,
      saving,
      commitHistory,
      refresh,
    ],
  );

  const resetMask = () => {
    if (
      !imageWidth ||
      !imageHeight ||
      loading ||
      saving
    ) {
      return;
    }

    const emptyMask: MaskBuffer = new Uint8Array(
      imageWidth * imageHeight,
    );

    maskRef.current = emptyMask;

    commitHistory();
    refresh();

    cancelPolygon();
    setError("");
  };

  /* =========================================================
     GEOJSON EXPORT
  ========================================================= */

  const handleExportGeoJSON = () => {
    try {
      if (
        !imageWidth ||
        !imageHeight ||
        maskRef.current.length !== imageWidth * imageHeight
      ) {
        throw new Error(
          "Dimensi semantic mask tidak valid.",
        );
      }

      const geojson = semanticMaskToGeoJSON(
        {
          data: maskRef.current,
          width: imageWidth,
          height: imageHeight,
        },
        {
          name: title || "BrainTumor-Segmentation",
          labelSchema: maskSchema === "binary_foreground"
            ? "binary_foreground"
            : "with_background",
        },
      );

      if (!geojson.features.length) {
        throw new Error(
          "Tidak ada area tumor yang dapat diekspor.",
        );
      }

      downloadGeoJSON(
        geojson,
        `segmentation-${imageWidth}x${imageHeight}.geojson`,
      );

      setGeoJSONMessage(
        `${geojson.features.length} polygon berhasil diekspor.`,
      );

      setGeoJSONMessageType("success");
    } catch (exportError) {
      setGeoJSONMessage(
        exportError instanceof Error
          ? exportError.message
          : "Gagal mengekspor GeoJSON.",
      );

      setGeoJSONMessageType("error");
    }
  };

  /* =========================================================
     GEOJSON IMPORT
  ========================================================= */

  const handleImportGeoJSON = async (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];

    if (!file) return;

    try {
      setGeoJSONBusy(true);
      setGeoJSONMessage("");
      setError("");

      if (!imageWidth || !imageHeight) {
        throw new Error(
          "Gambar MRI belum selesai dimuat.",
        );
      }

      const geojson = await readGeoJSONFile(file);

      if (
        geojson.metadata.image_width !== imageWidth ||
        geojson.metadata.image_height !== imageHeight
      ) {
        throw new Error(
          `Dimensi GeoJSON (${geojson.metadata.image_width} × ${geojson.metadata.image_height}) tidak sesuai dengan MRI (${imageWidth} × ${imageHeight}).`,
        );
      }

      if (!geojson.features.length) {
        throw new Error(
          "File GeoJSON tidak memiliki polygon.",
        );
      }

      const nextMask: MaskBuffer = new Uint8Array(
        imageWidth * imageHeight,
      );

      for (const feature of geojson.features) {
        const classId = feature.properties.class_id;

        const allowedClassIds = maskSchema === "binary_foreground"
          ? [1]
          : [1, 2, 3];

        if (!allowedClassIds.includes(classId)) {
          throw new Error(
            maskSchema === "binary_foreground"
              ? `Class ID ${classId} tidak valid untuk mask biner. Hanya foreground ID 1 yang didukung.`
              : `Class ID ${classId} tidak valid. Hanya kelas 1, 2, dan 3 yang didukung.`,
          );
        }

        const rings = feature.geometry.coordinates;

        validateGeoJSONCoordinates(
          rings,
          imageWidth,
          imageHeight,
        );

        const outerRing = rings[0];

        const minX = Math.max(
          0,
          Math.floor(
            Math.min(...outerRing.map((point) => point[0])),
          ),
        );

        const maxX = Math.min(
          imageWidth - 1,
          Math.ceil(
            Math.max(...outerRing.map((point) => point[0])),
          ),
        );

        const minY = Math.max(
          0,
          Math.floor(
            Math.min(...outerRing.map((point) => point[1])),
          ),
        );

        const maxY = Math.min(
          imageHeight - 1,
          Math.ceil(
            Math.max(...outerRing.map((point) => point[1])),
          ),
        );

        for (let y = minY; y <= maxY; y += 1) {
          for (let x = minX; x <= maxX; x += 1) {
            if (
              pointInsideGeoJSONPolygon(
                x + 0.5,
                y + 0.5,
                rings,
              )
            ) {
              // Jika polygon bertumpang tindih,
              // feature yang muncul terakhir akan menang.
              nextMask[y * imageWidth + x] = classId;
            }
          }
        }
      }

      if (masksEqual(maskRef.current, nextMask)) {
        setGeoJSONMessage(
          "GeoJSON tidak menghasilkan perubahan pada mask.",
        );

        setGeoJSONMessageType("success");
        return;
      }

      maskRef.current = nextMask;

      commitHistory();
      refresh();

      cancelPolygon();

      setGeoJSONMessage(
        `${geojson.features.length} polygon berhasil diimpor ke semantic mask.`,
      );

      setGeoJSONMessageType("success");
    } catch (importError) {
      setGeoJSONMessage(
        importError instanceof Error
          ? importError.message
          : "Gagal mengimpor GeoJSON.",
      );

      setGeoJSONMessageType("error");
    } finally {
      setGeoJSONBusy(false);

      // Memungkinkan file yang sama dipilih kembali.
      event.target.value = "";
    }
  };

  /* =========================================================
     ZOOM
  ========================================================= */

  const handleZoomIn = () => {
    setZoom((current) =>
      Math.min(
        MAX_ZOOM,
        Number((current + 0.25).toFixed(2)),
      ),
    );
  };

  const handleZoomOut = () => {
    setZoom((current) =>
      Math.max(
        MIN_ZOOM,
        Number((current - 0.25).toFixed(2)),
      ),
    );
  };

  /* =========================================================
     SAVE MASK
  ========================================================= */

  const handleSave = async () => {
    if (
      !imageWidth ||
      !imageHeight ||
      saving ||
      loading
    ) {
      return;
    }

    if (polygonPoints.length > 0) {
      setError(
        "Selesaikan atau batalkan polygon sebelum menyimpan.",
      );

      return;
    }

    try {
      setSaving(true);
      setError("");

      const canvas = document.createElement("canvas");

      canvas.width = imageWidth;
      canvas.height = imageHeight;

      const context = canvas.getContext("2d");

      if (!context) {
        throw new Error(
          "Tidak dapat membuat PNG mask.",
        );
      }

      const imageData = context.createImageData(
        imageWidth,
        imageHeight,
      );

      const mask = maskRef.current;

      for (let i = 0; i < mask.length; i += 1) {
        const classId = mask[i];
        const offset = i * 4;

        // Semantic mask: grayscale ID 0, 1, 2, 3.
        imageData.data[offset] = classId;
        imageData.data[offset + 1] = classId;
        imageData.data[offset + 2] = classId;
        imageData.data[offset + 3] = 255;
      }

      context.putImageData(imageData, 0, 0);

      const dataUrl = canvas.toDataURL("image/png");
      const base64 = normalizeBase64(dataUrl);

      const resultStatistics = calculateStatistics(
        mask,
        imageWidth,
        imageHeight,
        maskSchema,
      );

      await onSave(base64, resultStatistics);

      setStatistics(resultStatistics);
    } catch (saveError) {
      setError(
        saveError instanceof Error
          ? saveError.message
          : "Gagal menyimpan hasil segmentasi.",
      );
    } finally {
      setSaving(false);
    }
  };

  /* =========================================================
     POLYGON SVG DISPLAY
  ========================================================= */

  const polygonColor = currentClassInfo.color;

  const polygonPointsString = polygonPoints
    .map((point) => `${point.x},${point.y}`)
    .join(" ");

  /* =========================================================
     RENDER
  ========================================================= */

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-slate-950 text-white">

      {/* HEADER */}

      <header className="flex min-h-16 items-center justify-between border-b border-slate-700 px-4 py-3">
        <div className="min-w-0">
          <h2 className="truncate text-lg font-semibold">
            {title}
          </h2>

          <p className="text-xs text-slate-400">
            Tumor Analysis Workspace
          </p>
        </div>

        <button
          type="button"
          onClick={onClose}
          disabled={saving}
          className="rounded-lg p-2 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
          aria-label="Close editor"
        >
          <X size={21} />
        </button>
      </header>

      {/* TOOLBAR */}

      <div className="flex flex-wrap items-center gap-3 border-b border-slate-700 bg-slate-900 px-4 py-3">
        <div className="flex items-center gap-1 rounded-lg border border-slate-700 p-1">
          <button
            type="button"
            onClick={() => {
              cancelPolygon();
              setEditorMode("refinement");
              setTool("brush");
            }}
            disabled={loading || saving}
            className={`rounded-md px-3 py-2 text-xs font-semibold ${
              editorMode === "refinement"
                ? "bg-emerald-700 text-white"
                : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            Mask Refinement
          </button>
          <button
            type="button"
            onClick={() => {
              setEditorMode("polygon");
              startNewPolygon();
            }}
            disabled={loading || saving}
            className={`rounded-md px-3 py-2 text-xs font-semibold ${
              editorMode === "polygon"
                ? "bg-purple-700 text-white"
                : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            Polygon Editor
          </button>
        </div>

        <div className="h-7 w-px bg-slate-700" />

        <div className="flex items-center gap-1">
          {editorMode === "refinement" && (
          <>
          <button
            type="button"
            onClick={() => setTool("brush")}
            disabled={loading || saving}
            className={`rounded-lg p-2 ${
              tool === "brush"
                ? "bg-green-700 text-white"
                : "text-slate-300 hover:bg-slate-800"
            } disabled:opacity-40`}
            title="Brush"
          >
            <Brush size={18} />
          </button>

          <button
            type="button"
            onClick={() => setTool("eraser")}
            disabled={loading || saving}
            className={`rounded-lg p-2 ${
              tool === "eraser"
                ? "bg-green-700 text-white"
                : "text-slate-300 hover:bg-slate-800"
            } disabled:opacity-40`}
            title="Eraser"
          >
            <Eraser size={18} />
          </button>

          <button
            type="button"
            onClick={() => setTool("pan")}
            disabled={loading || saving}
            className={`rounded-lg p-2 ${
              tool === "pan"
                ? "bg-green-700 text-white"
                : "text-slate-300 hover:bg-slate-800"
            } disabled:opacity-40`}
            title="Pan"
          >
            <Hand size={18} />
          </button>

          </>
          )}
          {editorMode === "polygon" && (
            <button
              type="button"
              onClick={startNewPolygon}
              disabled={loading || saving}
              className={`rounded-lg p-2 ${
                tool === "polygon"
                  ? "bg-purple-700 text-white"
                  : "text-slate-300 hover:bg-slate-800"
              } disabled:opacity-40`}
              title="Start polygon"
            >
              <Pentagon size={18} />
            </button>
          )}
        </div>

        <div className="h-7 w-px bg-slate-700" />

        <button
          type="button"
          onClick={undo}
          disabled={!canUndo || saving || loading}
          className="rounded-lg p-2 text-slate-300 hover:bg-slate-800 disabled:opacity-30"
          title="Undo"
        >
          <Undo2 size={18} />
        </button>

        <button
          type="button"
          onClick={redo}
          disabled={!canRedo || saving || loading}
          className="rounded-lg p-2 text-slate-300 hover:bg-slate-800 disabled:opacity-30"
          title="Redo"
        >
          <Redo2 size={18} />
        </button>

        <div className="h-7 w-px bg-slate-700" />

        <button
          type="button"
          onClick={handleZoomOut}
          disabled={loading || saving}
          className="rounded-lg p-2 hover:bg-slate-800 disabled:opacity-40"
          title="Zoom out"
        >
          <ZoomOut size={18} />
        </button>

        <span className="min-w-12 text-center text-xs text-slate-300">
          {Math.round(zoom * 100)}%
        </span>

        <button
          type="button"
          onClick={handleZoomIn}
          disabled={loading || saving}
          className="rounded-lg p-2 hover:bg-slate-800 disabled:opacity-40"
          title="Zoom in"
        >
          <ZoomIn size={18} />
        </button>

        <div className="h-7 w-px bg-slate-700" />

        <button
          type="button"
          onClick={resetMask}
          disabled={loading || saving}
          className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 disabled:opacity-40"
        >
          <RotateCcw size={16} />
          Reset
        </button>

        <div className="ml-auto flex items-center gap-2">
          <button
            type="button"
            onClick={handleSave}
            disabled={loading || saving || !imageWidth}
            className="flex items-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-semibold hover:bg-green-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {saving ? (
              <LoaderCircle
                size={17}
                className="animate-spin"
              />
            ) : (
              <Save size={17} />
            )}

            {saving ? "Saving..." : "Save Mask"}
          </button>
        </div>
      </div>

      {/* MAIN */}

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden lg:flex-row">

        {/* IMAGE CANVAS */}

        <main className="relative flex min-h-[350px] flex-1 items-center justify-center overflow-hidden bg-black">

          {loading && (
            <div className="flex flex-col items-center gap-3 text-slate-300">
              <LoaderCircle
                size={32}
                className="animate-spin"
              />

              <span className="text-sm">
                Loading MRI image...
              </span>
            </div>
          )}

          {!loading && error && !imageWidth && (
            <div className="max-w-md rounded-xl border border-red-500/30 bg-red-950/40 p-5 text-center text-sm text-red-300">
              {error}
            </div>
          )}

          {!loading && imageWidth > 0 && (
            <div
              className="relative shrink-0"
              style={{
                width: imageWidth * zoom,
                height: imageHeight * zoom,
                transform: `translate(${pan.x}px, ${pan.y}px)`,
              }}
            >
              <canvas
                ref={imageCanvasRef}
                className="absolute inset-0 block max-w-none"
                style={{
                  width: imageWidth * zoom,
                  height: imageHeight * zoom,
                }}
              />

              <canvas
                ref={maskCanvasRef}
                className="absolute inset-0 block max-w-none"
                style={{
                  width: imageWidth * zoom,
                  height: imageHeight * zoom,
                  touchAction: "none",
                  cursor:
                    tool === "pan"
                      ? "grab"
                      : tool === "eraser"
                        ? "cell"
                        : "crosshair",
                }}
                onPointerDown={handlePointerDown}
                onPointerMove={handlePointerMove}
                onPointerUp={handlePointerUp}
                onPointerCancel={handlePointerUp}
                onLostPointerCapture={() => handlePointerUp()}
              />

              {/* POLYGON OVERLAY */}

              {polygonPoints.length > 0 && (
                <svg
                  viewBox={`0 0 ${imageWidth} ${imageHeight}`}
                  className="pointer-events-none absolute inset-0"
                  style={{
                    width: imageWidth * zoom,
                    height: imageHeight * zoom,
                    overflow: "visible",
                  }}
                >
                  {polygonClosed &&
                    polygonPoints.length >= 3 && (
                      <polygon
                        points={polygonPointsString}
                        fill={polygonColor}
                        fillOpacity={0.16}
                        stroke={polygonColor}
                        strokeWidth={2 / zoom}
                        strokeDasharray={`${6 / zoom} ${4 / zoom}`}
                      />
                    )}

                  {!polygonClosed &&
                    polygonPoints.length >= 2 && (
                      <polyline
                        points={polygonPointsString}
                        fill="none"
                        stroke={polygonColor}
                        strokeWidth={2 / zoom}
                        strokeDasharray={`${5 / zoom} ${4 / zoom}`}
                      />
                    )}

                  {polygonPoints.map((point, index) => (
                    <g key={index}>
                      <circle
                        cx={point.x}
                        cy={point.y}
                        r={
                          selectedVertexIndex === index
                            ? 7 / zoom
                            : 5 / zoom
                        }
                        fill={
                          selectedVertexIndex === index
                            ? "#ffffff"
                            : polygonColor
                        }
                        stroke={polygonColor}
                        strokeWidth={2 / zoom}
                      />

                      <text
                        x={point.x + 8 / zoom}
                        y={point.y - 8 / zoom}
                        fontSize={11 / zoom}
                        fill="white"
                        stroke="#000000"
                        strokeWidth={2 / zoom}
                        paintOrder="stroke"
                      >
                        {index + 1}
                      </text>
                    </g>
                  ))}
                </svg>
              )}
            </div>
          )}

          {!loading && imageWidth > 0 && (
            <div className="absolute bottom-3 left-3 rounded-lg bg-black/70 px-3 py-2 text-xs text-slate-300">
              {imageWidth} × {imageHeight} px
            </div>
          )}

          {tool === "polygon" && (
            <div className="absolute left-3 top-3 max-w-sm rounded-lg border border-purple-500/40 bg-slate-900/95 px-3 py-2 text-xs text-purple-200">
              <div className="mb-1 flex items-center gap-2 font-semibold">
                <Pentagon size={14} />
                Polygon Mode
              </div>

              {!polygonClosed
                ? "Klik pada gambar MRI untuk menambahkan titik. Klik titik pertama untuk menutup polygon."
                : "Geser titik polygon untuk memperbaiki batas area."}

              <div className="mt-1 text-purple-300">
                {polygonPoints.length} titik
              </div>
            </div>
          )}
        </main>

        {/* SIDEBAR */}

        <aside className="w-full shrink-0 space-y-5 overflow-y-auto border-t border-slate-700 bg-slate-900 p-4 lg:w-80 lg:border-l lg:border-t-0">

          {/* CLASS */}

          <section>
            <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
              <Layers size={17} />
              {maskSchema === "binary_foreground"
                ? "Prediction label"
                : "Tumor Class"}
            </h3>

            <div className="space-y-2">
              {(maskSchema === "binary_foreground"
                ? ([1] as TumorClass[])
                : ([1, 2, 3] as TumorClass[])).map(
                (classId) => {
                  const info = maskSchema === "binary_foreground"
                    ? currentClassInfo
                    : CLASS_INFO[classId];

                  return (
                    <button
                      key={classId}
                      type="button"
                      onClick={() => setSelectedClass(classId)}
                      disabled={loading || saving}
                      className={`flex w-full items-center gap-3 rounded-lg border p-3 text-left text-sm transition-colors ${
                        selectedClass === classId
                          ? "border-green-500 bg-green-950/40"
                          : "border-slate-700 hover:bg-slate-800"
                      } disabled:opacity-40`}
                    >
                      <span
                        className="h-4 w-4 rounded-full"
                        style={{
                          backgroundColor: info.color,
                        }}
                      />

                      <span className="flex-1">
                        {info.name}
                      </span>

                      <span className="text-xs text-slate-500">
                        ID {classId}
                      </span>
                    </button>
                  );
                },
              )}
            </div>
          </section>

          <div className="border-t border-slate-700" />

          {/* POLYGON MODE */}

          {editorMode === "polygon" && (
          <>
          <section className="space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold">
              <Pentagon size={17} />
              Polygon Editor
            </h3>

            <p className="text-xs leading-relaxed text-slate-400">
              Buat polygon untuk menandai area tumor pada gambar MRI.
              Polygon akan diterapkan sebagai kelas{" "}
              <span
                className="font-semibold"
                style={{ color: currentClassInfo.color }}
              >
                {currentClassInfo.name}
              </span>.
            </p>

            <div className="rounded-lg border border-slate-700 bg-slate-800/70 p-3">
              <div className="mb-2 flex justify-between text-xs">
                <span className="text-slate-400">
                  Polygon Points
                </span>

                <span className="font-semibold text-white">
                  {polygonPoints.length}
                </span>
              </div>

              <div className="mb-3 h-1.5 overflow-hidden rounded-full bg-slate-700">
                <div
                  className="h-full rounded-full bg-purple-500"
                  style={{
                    width: `${Math.min(
                      100,
                      (polygonPoints.length / 10) * 100,
                    )}%`,
                  }}
                />
              </div>

              <div className="space-y-2">
                {!polygonClosed ? (
                  <>
                    <button
                      type="button"
                      onClick={finishPolygon}
                      disabled={
                        polygonPoints.length <
                          POLYGON_MIN_POINTS ||
                        loading ||
                        saving
                      }
                      className="flex w-full items-center justify-center gap-2 rounded-lg bg-purple-600 px-3 py-2.5 text-sm font-medium hover:bg-purple-500 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <Check size={16} />
                      Finish Polygon
                    </button>

                    <button
                      type="button"
                      onClick={removeLastPolygonPoint}
                      disabled={
                        polygonPoints.length === 0 ||
                        polygonClosed ||
                        loading ||
                        saving
                      }
                      className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-600 px-3 py-2 text-sm hover:bg-slate-700 disabled:opacity-40"
                    >
                      <Undo2 size={15} />
                      Remove Last Point
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={applyPolygon}
                      disabled={loading || saving}
                      className="flex w-full items-center justify-center gap-2 rounded-lg bg-green-600 px-3 py-2.5 text-sm font-semibold hover:bg-green-500 disabled:opacity-40"
                    >
                      <Check size={16} />
                      Apply Polygon to Mask
                    </button>

                    <button
                      type="button"
                      onClick={removeSelectedVertex}
                      disabled={
                        selectedVertexIndex === null ||
                        polygonPoints.length <=
                          POLYGON_MIN_POINTS ||
                        loading ||
                        saving
                      }
                      className="flex w-full items-center justify-center gap-2 rounded-lg border border-amber-600/60 px-3 py-2 text-sm text-amber-300 hover:bg-amber-950/40 disabled:opacity-40"
                    >
                      <Trash2 size={15} />
                      Remove Selected Vertex
                    </button>
                  </>
                )}

                <button
                  type="button"
                  onClick={cancelPolygon}
                  disabled={
                    polygonPoints.length === 0 ||
                    loading ||
                    saving
                  }
                  className="flex w-full items-center justify-center gap-2 rounded-lg border border-red-500/40 px-3 py-2 text-sm text-red-300 hover:bg-red-950/40 disabled:opacity-40"
                >
                  <X size={15} />
                  Cancel Polygon
                </button>
              </div>
            </div>

            {polygonClosed && (
              <div className="rounded-lg border border-green-500/30 bg-green-950/20 p-3 text-xs text-green-300">
                <div className="flex items-center gap-2 font-semibold">
                  <MousePointer2 size={14} />
                  Vertex Editing
                </div>

                <p className="mt-1 leading-relaxed">
                  Klik titik pada polygon, kemudian geser untuk
                  memperbaiki batas area.
                </p>

                {selectedVertexIndex !== null && (
                  <p className="mt-2 font-semibold">
                    Titik terpilih: {selectedVertexIndex + 1}
                  </p>
                )}
              </div>
            )}

            {polygonMessage && (
              <div
                role="status"
                className="rounded-lg border border-purple-500/30 bg-purple-950/30 p-3 text-xs leading-relaxed text-purple-200"
              >
                {polygonMessage}
              </div>
            )}

            <button
              type="button"
              onClick={startNewPolygon}
              disabled={loading || saving}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40"
            >
              <Plus size={14} />
              Start New Polygon
            </button>
          </section>

          <div className="border-t border-slate-700" />

          {/* GEOJSON IMPORT / EXPORT */}

          <section className="space-y-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold">
              <FileJson size={17} />
              GeoJSON Import / Export
            </h3>

            <p className="text-xs leading-relaxed text-slate-400">
              Impor anotasi polygon atau ekspor semantic mask ke
              GeoJSON menggunakan koordinat pixel gambar MRI.
            </p>

            <input
              ref={geoJSONInputRef}
              type="file"
              accept=".geojson,application/geo+json,application/json"
              onChange={handleImportGeoJSON}
              className="hidden"
              disabled={
                loading ||
                saving ||
                geoJSONBusy ||
                !imageWidth
              }
            />

            <button
              type="button"
              onClick={() =>
                geoJSONInputRef.current?.click()
              }
              disabled={
                loading ||
                saving ||
                geoJSONBusy ||
                !imageWidth
              }
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-600 px-3 py-2.5 text-sm font-medium hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {geoJSONBusy ? (
                <LoaderCircle
                  size={16}
                  className="animate-spin"
                />
              ) : (
                <Upload size={16} />
              )}

              Import GeoJSON
            </button>

            <button
              type="button"
              onClick={handleExportGeoJSON}
              disabled={
                loading ||
                saving ||
                geoJSONBusy ||
                !imageWidth
              }
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2.5 text-sm font-medium hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Download size={16} />
              Export GeoJSON
            </button>

            {geoJSONMessage && (
              <div
                role="status"
                className={`rounded-lg border p-3 text-xs leading-relaxed ${
                  geoJSONMessageType === "success"
                    ? "border-green-500/30 bg-green-950/30 text-green-300"
                    : "border-red-500/30 bg-red-950/30 text-red-300"
                }`}
              >
                {geoJSONMessage}
              </div>
            )}

            <p className="text-[11px] text-slate-500">
              Image dimensions: {imageWidth} × {imageHeight} px
            </p>

            <p className="text-[11px] leading-relaxed text-slate-500">
              Import mengganti isi mask saat ini. Jika polygon
              bertumpang tindih, feature terakhir dalam file
              GeoJSON akan menentukan kelas pixel.
            </p>
          </section>
          </>
          )}

          {editorMode === "refinement" && (
          <>
          <div className="border-t border-slate-700" />

          {/* BRUSH SETTINGS */}

          <section>
            <h3 className="mb-3 text-sm font-semibold">
              Brush Settings
            </h3>

            <div className="mb-4">
              <div className="mb-2 flex justify-between text-xs text-slate-300">
                <label htmlFor="brushSize">
                  Brush Size
                </label>

                <span>{brushSize} px</span>
              </div>

              <input
                id="brushSize"
                type="range"
                min={1}
                max={100}
                value={brushSize}
                onChange={(event) =>
                  setBrushSize(Number(event.target.value))
                }
                className="w-full accent-green-500"
              />
            </div>

            <div>
              <div className="mb-2 flex justify-between text-xs text-slate-300">
                <label htmlFor="maskOpacity">
                  Mask Opacity
                </label>

                <span>{Math.round(opacity * 100)}%</span>
              </div>

              <input
                id="maskOpacity"
                type="range"
                min={0}
                max={100}
                value={Math.round(opacity * 100)}
                onChange={(event) =>
                  setOpacity(Number(event.target.value) / 100)
                }
                className="w-full accent-green-500"
              />
            </div>

            <div className="mt-3 rounded-lg bg-slate-800 p-3 text-xs text-slate-300">
              Active tool:{" "}
              <strong className="text-white">
                {tool.toUpperCase()}
              </strong>

              <br />

              Active class:{" "}
              <strong style={{ color: currentClassInfo.color }}>
                {currentClassInfo.name}
              </strong>
            </div>
          </section>

          <div className="border-t border-slate-700" />

          {/* REFINEMENT */}

          <section>
            <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold">
              <WandSparkles size={17} />
              Mask Refinement
            </h3>

            <p className="mb-3 text-xs leading-relaxed text-slate-400">
              Operasi diterapkan pada kelas{" "}
              <span style={{ color: currentClassInfo.color }}>
                {currentClassInfo.name}
              </span>{" "}
              yang sedang dipilih.
            </p>

            <div className="space-y-2">
              <button
                type="button"
                onClick={() => applyRefinement("opening")}
                disabled={loading || saving}
                className="w-full rounded-lg border border-slate-700 px-3 py-2.5 text-left text-sm hover:border-green-600 hover:bg-slate-800 disabled:opacity-40"
              >
                <span className="font-medium">
                  Morphological Opening
                </span>

                <p className="mt-1 text-xs text-slate-400">
                  Mengurangi noise dan tonjolan kecil.
                </p>
              </button>

              <button
                type="button"
                onClick={() => applyRefinement("closing")}
                disabled={loading || saving}
                className="w-full rounded-lg border border-slate-700 px-3 py-2.5 text-left text-sm hover:border-green-600 hover:bg-slate-800 disabled:opacity-40"
              >
                <span className="font-medium">
                  Morphological Closing
                </span>

                <p className="mt-1 text-xs text-slate-400">
                  Menutup lubang kecil pada mask.
                </p>
              </button>

              <button
                type="button"
                onClick={() => applyRefinement("smoothing")}
                disabled={loading || saving}
                className="w-full rounded-lg border border-slate-700 px-3 py-2.5 text-left text-sm hover:border-green-600 hover:bg-slate-800 disabled:opacity-40"
              >
                <span className="font-medium">
                  Majority Smoothing
                </span>

                <p className="mt-1 text-xs text-slate-400">
                  Menghaluskan batas mask berdasarkan tetangga.
                </p>
              </button>

              <button
                type="button"
                onClick={() => applyRefinement("fill-holes")}
                disabled={loading || saving}
                className="w-full rounded-lg border border-slate-700 px-3 py-2.5 text-left text-sm hover:border-green-600 hover:bg-slate-800 disabled:opacity-40"
              >
                <span className="font-medium">
                  Fill Enclosed Holes
                </span>

                <p className="mt-1 text-xs text-slate-400">
                  Mengisi komponen background tertutup pada kelas aktif tanpa menimpa kelas tumor lain.
                </p>
              </button>
            </div>

            <div className="mt-4">
              <div className="mb-2 flex justify-between text-xs text-slate-300">
                <label htmlFor="minimumArea">
                  Minimum Component Area
                </label>

                <span>{minimumArea} px</span>
              </div>

              <input
                id="minimumArea"
                type="range"
                min={1}
                max={500}
                step={1}
                value={minimumArea}
                onChange={(event) =>
                  setMinimumArea(Number(event.target.value))
                }
                className="w-full accent-green-500"
              />

              <button
                type="button"
                onClick={() =>
                  applyRefinement("remove-small")
                }
                disabled={loading || saving}
                className="mt-2 w-full rounded-lg bg-amber-600/90 px-3 py-2.5 text-sm font-medium hover:bg-amber-500 disabled:opacity-40"
              >
                Remove Small Components
              </button>
            </div>
          </section>

          <div className="border-t border-slate-700" />

          {/* STATISTICS */}

          <section>
            <h3 className="mb-3 text-sm font-semibold">
              Mask Statistics
            </h3>

            <div className="space-y-3">
              {statistics?.classes.map((item) => {
                const classColor =
                  item.class_id === 0
                    ? "#94a3b8"
                    : CLASS_INFO[
                        item.class_id as TumorClass
                      ].color;

                return (
                  <div key={item.class_id}>
                    <div className="mb-1 flex justify-between text-xs">
                      <span className="flex items-center gap-2 text-slate-300">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{
                            backgroundColor: classColor,
                          }}
                        />

                        {item.class_name}
                      </span>

                      <span className="text-slate-400">
                        {item.percentage.toFixed(2)}%
                      </span>
                    </div>

                    <div className="h-1.5 overflow-hidden rounded-full bg-slate-700">
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${item.percentage}%`,
                          backgroundColor: classColor,
                        }}
                      />
                    </div>

                    <p className="mt-1 text-right text-[10px] text-slate-500">
                      {item.pixel_count.toLocaleString()} pixels
                    </p>
                  </div>
                );
              })}
            </div>
          </section>
          </>
          )}

          <div className="border-t border-slate-700" />

          {/* HISTORY */}

          <section className="text-xs text-slate-400">
            <div className="flex justify-between">
              <span>Undo / Redo History</span>

              <span>
                {historyPosition + 1} / {historyLength}
              </span>
            </div>

            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-700">
              <div
                className="h-full rounded-full bg-green-500"
                style={{
                  width: `${
                    historyLength > 1
                      ? (historyPosition /
                          (historyLength - 1)) *
                        100
                      : 0
                  }%`,
                }}
              />
            </div>
          </section>

          {/* ERROR */}

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-red-500/30 bg-red-950/40 p-3 text-xs text-red-300"
            >
              {error}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
