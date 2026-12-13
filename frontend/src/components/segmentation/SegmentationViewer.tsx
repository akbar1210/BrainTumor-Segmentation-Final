
import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import MaskOverlay, {
  type SegmentationLabelSchema,
} from "./MaskOverlay";

interface SegmentationViewerProps {
  title: string;
  imageUrl: string | null;
  maskBase64?: string | null;
  loading?: boolean;
  allowOverlay?: boolean;
  width?: number;
  height?: number;
  labelSchema?: SegmentationLabelSchema;
}

interface PanState {
  pointerX: number;
  pointerY: number;
  offsetX: number;
  offsetY: number;
}

const MIN_ZOOM = 0.5;
const MAX_ZOOM = 5;
const ZOOM_STEP = 0.25;

function getDefaultOpacity(): number {
  try {
    const stored = localStorage.getItem(
      "bts_default_overlay_opacity",
    );

    if (stored === null) {
      return 0.65;
    }

    const value = Number(stored);

    if (
      Number.isFinite(value) &&
      value >= 0.1 &&
      value <= 1
    ) {
      return value;
    }
  } catch {
    // Gunakan nilai default jika localStorage tidak tersedia.
  }

  return 0.65;
}

export default function SegmentationViewer({
  title,
  imageUrl,
  maskBase64 = null,
  loading = false,
  allowOverlay = true,
  width,
  height,
  labelSchema = "with_background",
}: SegmentationViewerProps) {
  const [overlayVisible, setOverlayVisible] =
    useState(true);

  const [opacity, setOpacity] = useState(
    getDefaultOpacity,
  );

  const [zoom, setZoom] = useState(1);

  const [panMode, setPanMode] = useState(false);

  const [offset, setOffset] = useState({
    x: 0,
    y: 0,
  });

  const panRef = useRef<PanState | null>(null);

  const hasMask =
    Boolean(maskBase64) && allowOverlay;

  /*
   * Aktifkan kembali overlay ketika hasil mask berubah.
   */
  useEffect(() => {
    if (maskBase64 && allowOverlay) {
      setOverlayVisible(true);
    }
  }, [maskBase64, allowOverlay]);

  /*
   * Simpan opacity pengguna.
   */
  useEffect(() => {
    try {
      localStorage.setItem(
        "bts_default_overlay_opacity",
        String(opacity),
      );
    } catch {
      // Tidak mengganggu visualisasi jika penyimpanan gagal.
    }
  }, [opacity]);

  /*
   * Reset tampilan saat MRI berubah.
   */
  useEffect(() => {
    setZoom(1);
    setOffset({ x: 0, y: 0 });
    setPanMode(false);
    panRef.current = null;
  }, [imageUrl]);

  const clampZoom = useCallback(
    (value: number) =>
      Math.min(
        MAX_ZOOM,
        Math.max(MIN_ZOOM, value),
      ),
    [],
  );

  const zoomIn = useCallback(() => {
    setZoom((current) =>
      clampZoom(current + ZOOM_STEP),
    );
  }, [clampZoom]);

  const zoomOut = useCallback(() => {
    setZoom((current) =>
      clampZoom(current - ZOOM_STEP),
    );
  }, [clampZoom]);

  const resetView = useCallback(() => {
    setZoom(1);
    setOffset({ x: 0, y: 0 });
    setPanMode(false);
    panRef.current = null;
  }, []);

  const handlePointerDown = (
    event: React.PointerEvent<HTMLDivElement>,
  ) => {
    if (!panMode || event.button !== 0) {
      return;
    }

    event.preventDefault();

    event.currentTarget.setPointerCapture(
      event.pointerId,
    );

    panRef.current = {
      pointerX: event.clientX,
      pointerY: event.clientY,
      offsetX: offset.x,
      offsetY: offset.y,
    };
  };

  const handlePointerMove = (
    event: React.PointerEvent<HTMLDivElement>,
  ) => {
    if (!panMode || !panRef.current) {
      return;
    }

    const pan = panRef.current;

    setOffset({
      x:
        pan.offsetX +
        event.clientX -
        pan.pointerX,

      y:
        pan.offsetY +
        event.clientY -
        pan.pointerY,
    });
  };

  const handlePointerUp = (
    event: React.PointerEvent<HTMLDivElement>,
  ) => {
    panRef.current = null;

    if (
      event.currentTarget.hasPointerCapture(
        event.pointerId,
      )
    ) {
      event.currentTarget.releasePointerCapture(
        event.pointerId,
      );
    }
  };

  const toggleOverlay = () => {
    setOverlayVisible((current) => !current);
  };

  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">

      {/* HEADER */}

      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">

        <div>
          <h3 className="font-semibold text-slate-800">
            {title}
          </h3>

          <p className="mt-0.5 text-xs text-slate-500">
            {!hasMask
              ? "Original MRI image"
              : overlayVisible
                ? "MRI image with segmentation overlay"
                : "MRI image - overlay hidden"}
          </p>
        </div>

        {hasMask && (
          <button
            type="button"
            onClick={toggleOverlay}
            aria-pressed={overlayVisible}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              overlayVisible
                ? "bg-blue-50 text-blue-700"
                : "bg-slate-100 text-slate-600"
            }`}
          >
            {overlayVisible
              ? "Overlay aktif"
              : "Tampilkan overlay"}
          </button>
        )}
      </div>

      {/* IMAGE VIEWER */}

      <div className="relative flex min-h-[300px] items-center justify-center overflow-hidden bg-slate-950 p-3 md:min-h-[400px]">

        {loading ? (
          <div className="flex flex-col items-center gap-3 text-sm text-slate-300">

            <div className="h-7 w-7 animate-spin rounded-full border-2 border-slate-500 border-t-blue-400" />

            <span>
              Memproses atau memuat gambar...
            </span>
          </div>
        ) : imageUrl ? (
          <div
            className="relative inline-block max-h-[620px] max-w-full select-none"
            style={{
              transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})`,
              transformOrigin: "center center",
              cursor: panMode ? "grab" : "default",
              touchAction: "none",
            }}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerCancel={handlePointerUp}
          >

            <img
              src={imageUrl}
              alt={title}
              draggable={false}
              className="block max-h-[620px] max-w-full select-none object-contain"
            />

            {hasMask && (
              <MaskOverlay
                maskBase64={maskBase64}
                opacity={opacity}
                visible={overlayVisible}
                width={width}
                height={height}
                labelSchema={labelSchema}
              />
            )}
          </div>
        ) : (
          <div className="px-4 py-10 text-center text-sm text-slate-400">

            <p className="font-medium text-slate-300">
              MRI belum dipilih
            </p>

            <p className="mt-1">
              Pilih pasien dan gambar MRI untuk menampilkan visualisasi.
            </p>
          </div>
        )}
      </div>

      {/* VIEW CONTROLS */}

      {imageUrl && !loading && (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-4 py-3">

          <div className="flex flex-wrap items-center gap-2">

            <button
              type="button"
              onClick={zoomOut}
              disabled={zoom <= MIN_ZOOM}
              aria-label="Zoom out"
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
            >
              −
            </button>

            <span className="min-w-14 text-center text-xs font-semibold tabular-nums text-slate-700">
              {Math.round(zoom * 100)}%
            </span>

            <button
              type="button"
              onClick={zoomIn}
              disabled={zoom >= MAX_ZOOM}
              aria-label="Zoom in"
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
            >
              +
            </button>

            <button
              type="button"
              onClick={resetView}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Reset view
            </button>
          </div>

          <button
            type="button"
            onClick={() =>
              setPanMode((current) => !current)
            }
            aria-pressed={panMode}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              panMode
                ? "bg-blue-600 text-white"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200"
            }`}
          >
            {panMode ? "Pan aktif" : "Aktifkan pan"}
          </button>
        </div>
      )}

      {/* OVERLAY CONTROLS */}

      {hasMask && (
        <div className="border-t border-slate-200 px-4 py-3">

          <div className="mb-2 flex items-center justify-between gap-3">

            <label
              htmlFor={`overlay-opacity-${title.replace(/\s+/g, "-")}`}
              className="text-xs font-medium text-slate-600"
            >
              Overlay opacity
            </label>

            <span className="text-xs font-semibold tabular-nums text-slate-700">
              {Math.round(opacity * 100)}%
            </span>
          </div>

          <input
            id={`overlay-opacity-${title.replace(/\s+/g, "-")}`}
            type="range"
            min="0"
            max="100"
            step="1"
            value={Math.round(opacity * 100)}
            disabled={!overlayVisible}
            onChange={(event) =>
              setOpacity(
                Number(event.target.value) / 100,
              )
            }
            className="w-full accent-blue-600 disabled:opacity-40"
          />

          <div className="mt-1 flex justify-between text-[11px] text-slate-400">
            <span>Transparent</span>
            <span>Opaque</span>
          </div>
        </div>
      )}
    </section>
  );
}
