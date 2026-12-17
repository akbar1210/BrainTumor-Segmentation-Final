
import {
  useEffect,
  useRef,
} from "react";

export type SegmentationLabelSchema =
  | "with_background"
  | "without_background"
  | "binary_foreground";

interface MaskOverlayProps {
  maskBase64: string | null;
  opacity: number;
  visible: boolean;
  labelSchema?: SegmentationLabelSchema;
  width?: number;
  height?: number;
}

interface RGB {
  r: number;
  g: number;
  b: number;
}

/*
 * Warna semantic segmentation:
 *
 * 0 = Background
 * 1 = Glioma
 * 2 = Meningioma
 * 3 = Pituitary
 */
const CLASS_COLORS: Record<number, RGB> = {
  1: {
    r: 239,
    g: 68,
    b: 68,
  },
  2: {
    r: 59,
    g: 130,
    b: 246,
  },
  3: {
    r: 34,
    g: 197,
    b: 94,
  },
};

/*
 * Membersihkan Base64 dari data URI.
 */
function normalizeBase64(
  value: string,
): string {
  const trimmed = value.trim();

  const commaIndex = trimmed.indexOf(",");

  if (
    trimmed.startsWith("data:image/") &&
    commaIndex >= 0
  ) {
    return trimmed.slice(commaIndex + 1);
  }

  return trimmed.replace(/\s/g, "");
}

/*
 * Memastikan opacity berada pada rentang 0-1.
 */
function clampOpacity(
  value: number,
): number {
  if (!Number.isFinite(value)) {
    return 0.65;
  }

  return Math.max(
    0,
    Math.min(1, value),
  );
}

/*
 * Menggambar mask semantic menjadi overlay berwarna.
 */
export default function MaskOverlay({
  maskBase64,
  opacity,
  visible,
  labelSchema = "with_background",
  width,
  height,
}: MaskOverlayProps) {
  const canvasRef =
    useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;

    if (!canvas) {
      return;
    }

    const context = canvas.getContext("2d", {
      willReadFrequently: true,
    });

    if (!context) {
      console.error(
        "Browser tidak mendukung Canvas 2D.",
      );

      return;
    }

    /*
     * Bersihkan canvas jika overlay tidak aktif.
     */
    if (!visible || !maskBase64) {
      context.clearRect(
        0,
        0,
        canvas.width,
        canvas.height,
      );

      return;
    }

    let cancelled = false;

    const image = new Image();

    image.onload = () => {
      if (cancelled) {
        return;
      }

      try {
        const canvasWidth =
          width && width > 0
            ? width
            : image.naturalWidth;

        const canvasHeight =
          height && height > 0
            ? height
            : image.naturalHeight;

        if (
          !canvasWidth ||
          !canvasHeight ||
          !image.naturalWidth ||
          !image.naturalHeight
        ) {
          throw new Error(
            "Dimensi mask PNG tidak valid.",
          );
        }

        /*
         * Atur ukuran internal canvas.
         */
        canvas.width = canvasWidth;
        canvas.height = canvasHeight;

        /*
         * Canvas sementara untuk membaca nilai class ID.
         */
        const temporaryCanvas =
          document.createElement("canvas");

        temporaryCanvas.width = canvasWidth;
        temporaryCanvas.height = canvasHeight;

        const temporaryContext =
          temporaryCanvas.getContext("2d", {
            willReadFrequently: true,
          });

        if (!temporaryContext) {
          throw new Error(
            "Gagal membuat temporary canvas.",
          );
        }

        /*
         * Class ID merupakan nilai kategorikal.
         * Jangan menggunakan smoothing.
         */
        temporaryContext.imageSmoothingEnabled =
          false;

        temporaryContext.drawImage(
          image,
          0,
          0,
          canvasWidth,
          canvasHeight,
        );

        const imageData =
          temporaryContext.getImageData(
            0,
            0,
            canvasWidth,
            canvasHeight,
          );

        const pixels = imageData.data;

        const safeOpacity =
          clampOpacity(opacity);

        let foregroundPixels = 0;

        let unknownPixels = 0;

        /*
         * Backend project menyimpan mask
         * dalam format PNG grayscale uint8.
         *
         * Karena itu class ID dibaca dari
         * kanal merah. Untuk PNG grayscale,
         * nilai RGB memiliki nilai yang sama.
         */
        for (
          let index = 0;
          index < pixels.length;
          index += 4
        ) {
          const classId = pixels[index];

          /*
           * Background transparan.
           */
          if (
            (labelSchema === "with_background" ||
              labelSchema === "binary_foreground") &&
            classId === 0
          ) {
            pixels[index + 3] = 0;
            continue;
          }

          /*
           * Cari warna sesuai kelas.
           */
          const color =
            CLASS_COLORS[classId];

          /*
           * Label tidak dikenal dibuat transparan.
           */
          if (!color) {
            pixels[index + 3] = 0;
            unknownPixels += 1;
            continue;
          }

          pixels[index] = color.r;
          pixels[index + 1] = color.g;
          pixels[index + 2] = color.b;

          pixels[index + 3] = Math.round(
            255 * safeOpacity,
          );

          foregroundPixels += 1;
        }

        if (cancelled) {
          return;
        }

        /*
         * Bersihkan canvas utama.
         */
        context.clearRect(
          0,
          0,
          canvas.width,
          canvas.height,
        );

        /*
         * Tampilkan overlay.
         */
        context.putImageData(
          imageData,
          0,
          0,
        );

        /*
         * Informasi debugging.
         */
        if (
          foregroundPixels === 0 &&
          unknownPixels === 0
        ) {
          console.warn(
            "Mask tidak memiliki foreground class.",
          );
        }

        if (unknownPixels > 0) {
          console.warn(
            "Mask mengandung label yang tidak dikenali.",
            {
              unknownPixels,
              labelSchema,
            },
          );
        }

      } catch (error) {
        console.error(
          "Gagal memproses semantic mask:",
          error,
        );

        context.clearRect(
          0,
          0,
          canvas.width,
          canvas.height,
        );
      }
    };

    image.onerror = () => {
      if (cancelled) {
        return;
      }

      console.error(
        "Gagal membaca mask PNG Base64.",
        {
          maskLength: maskBase64.length,
          width,
          height,
          labelSchema,
        },
      );

      context.clearRect(
        0,
        0,
        canvas.width,
        canvas.height,
      );
    };

    /*
     * PNG Base64.
     */
    const normalized =
      normalizeBase64(maskBase64);

    if (!normalized) {
      console.error(
        "Mask Base64 kosong.",
      );

      return;
    }

    image.src =
      `data:image/png;base64,${normalized}`;

    /*
     * Cleanup.
     */
    return () => {
      cancelled = true;

      image.onload = null;
      image.onerror = null;
    };

  }, [
    maskBase64,
    opacity,
    visible,
    labelSchema,
    width,
    height,
  ]);

  return (
    <canvas
      ref={canvasRef}
      className="pointer-events-none absolute inset-0 h-full w-full"
      style={{
        width: "100%",
        height: "100%",
      }}
      aria-label="Segmentation mask overlay"
    />
  );
}
