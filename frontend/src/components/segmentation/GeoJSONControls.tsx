
import { useRef, useState } from "react";
import {
  Download,
  FileJson,
  Upload,
  LoaderCircle,
} from "lucide-react";

import {
  downloadGeoJSON,
  readGeoJSONFile,
  semanticMaskToGeoJSON,
} from "../../utils/segmentationGeoJson";

interface GeoJSONControlsProps {
  mask: Uint8Array<ArrayBuffer>;
  width: number;
  height: number;
  disabled?: boolean;
  onImport: (mask: Uint8Array<ArrayBuffer>) => void;
}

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
      x < ((xj - xi) * (y - yi)) / (yj - yi) + xi;

    if (intersects) inside = !inside;
  }

  return inside;
}

function pointInsidePolygon(
  x: number,
  y: number,
  rings: number[][][],
): boolean {
  if (!rings.length) return false;

  if (!pointInsideRing(x, y, rings[0])) {
    return false;
  }

  for (let i = 1; i < rings.length; i += 1) {
    if (pointInsideRing(x, y, rings[i])) {
      return false;
    }
  }

  return true;
}

export default function GeoJSONControls({
  mask,
  width,
  height,
  disabled = false,
  onImport,
}: GeoJSONControlsProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] = useState<
    "success" | "error"
  >("success");

  const showMessage = (
    text: string,
    type: "success" | "error",
  ) => {
    setMessage(text);
    setMessageType(type);
  };

  const handleExport = () => {
    try {
      if (!width || !height || mask.length !== width * height) {
        throw new Error("Dimensi semantic mask tidak valid.");
      }

      const geojson = semanticMaskToGeoJSON(
        {
          data: mask,
          width,
          height,
        },
        {
          name: "BrainTumor-Segmentation",
        },
      );

      if (geojson.features.length === 0) {
        throw new Error(
          "Tidak ada area tumor yang dapat diekspor.",
        );
      }

      downloadGeoJSON(
        geojson,
        `segmentation-${width}x${height}.geojson`,
      );

      showMessage(
        `${geojson.features.length} polygon berhasil diekspor.`,
        "success",
      );
    } catch (error) {
      showMessage(
        error instanceof Error
          ? error.message
          : "Gagal mengekspor GeoJSON.",
        "error",
      );
    }
  };

  const handleImport = async (
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];

    if (!file) return;

    setBusy(true);
    setMessage("");

    try {
      const geojson = await readGeoJSONFile(file);

      if (
        geojson.metadata.image_width !== width ||
        geojson.metadata.image_height !== height
      ) {
        throw new Error(
          `Dimensi GeoJSON (${geojson.metadata.image_width} × ${geojson.metadata.image_height}) tidak sesuai dengan MRI (${width} × ${height}).`,
        );
      }

      const nextMask = new Uint8Array(width * height);

      for (const feature of geojson.features) {
        const classId = feature.properties.class_id;

        if (![1, 2, 3].includes(classId)) {
          throw new Error("GeoJSON memiliki kelas tumor yang tidak valid.");
        }

        const rings = feature.geometry.coordinates;

        if (!rings.length || rings[0].length < 4) {
          throw new Error("Geometri polygon tidak valid.");
        }

        const outerRing = rings[0];

        const minX = Math.max(
          0,
          Math.floor(Math.min(...outerRing.map((p) => p[0]))),
        );

        const maxX = Math.min(
          width - 1,
          Math.ceil(Math.max(...outerRing.map((p) => p[0]))),
        );

        const minY = Math.max(
          0,
          Math.floor(Math.min(...outerRing.map((p) => p[1]))),
        );

        const maxY = Math.min(
          height - 1,
          Math.ceil(Math.max(...outerRing.map((p) => p[1]))),
        );

        for (let y = minY; y <= maxY; y += 1) {
          for (let x = minX; x <= maxX; x += 1) {
            if (
              pointInsidePolygon(
                x + 0.5,
                y + 0.5,
                rings,
              )
            ) {
              nextMask[y * width + x] = classId;
            }
          }
        }
      }

      onImport(nextMask);

      showMessage(
        `${geojson.features.length} polygon berhasil diimpor ke semantic mask.`,
        "success",
      );
    } catch (error) {
      showMessage(
        error instanceof Error
          ? error.message
          : "Gagal mengimpor GeoJSON.",
        "error",
      );
    } finally {
      setBusy(false);

      // Memungkinkan file yang sama dipilih kembali.
      event.target.value = "";
    }
  };

  return (
    <section className="space-y-3">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <FileJson size={17} />
        GeoJSON Import / Export
      </h3>

      <p className="text-xs leading-relaxed text-slate-400">
        Impor anotasi polygon atau ekspor semantic mask ke
        GeoJSON dengan koordinat pixel sesuai dimensi MRI.
      </p>

      <input
        ref={fileInputRef}
        type="file"
        accept=".geojson,application/geo+json,application/json"
        onChange={handleImport}
        className="hidden"
        disabled={disabled || busy || !width || !height}
      />

      <button
        type="button"
        onClick={() => fileInputRef.current?.click()}
        disabled={disabled || busy || !width || !height}
        className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-600 px-3 py-2.5 text-sm font-medium hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {busy ? (
          <LoaderCircle size={16} className="animate-spin" />
        ) : (
          <Upload size={16} />
        )}
        Import GeoJSON
      </button>

      <button
        type="button"
        onClick={handleExport}
        disabled={disabled || busy || !width || !height}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-3 py-2.5 text-sm font-medium hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
      >
        <Download size={16} />
        Export GeoJSON
      </button>

      {message && (
        <div
          role="status"
          className={`rounded-lg border p-3 text-xs leading-relaxed ${
            messageType === "success"
              ? "border-green-500/30 bg-green-950/30 text-green-300"
              : "border-red-500/30 bg-red-950/30 text-red-300"
          }`}
        >
          {message}
        </div>
      )}

      <p className="text-[11px] text-slate-500">
        Image dimensions: {width || 0} × {height || 0} px
      </p>
    </section>
  );
}
