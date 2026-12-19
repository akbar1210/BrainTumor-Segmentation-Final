import type {
  InferenceResult,
  ClassStatistic,
  ModelName,
} from "../../types/segmentation";

interface ModelResultCardProps {
  title: string;
  result: InferenceResult | null;
  modelName?: ModelName;
}

const APP_CLASSES: Record<number, string> = {
  0: "Background",
  1: "Glioma",
  2: "Meningioma",
  3: "Pituitary",
};

// ID kelas asli YOLO11-Seg: 0, 1, 2.
// Tidak termasuk background.
const YOLO_CLASSES: Record<number, string> = {
  0: "Glioma",
  1: "Meningioma",
  2: "Pituitary",
};

function getStatistics(
  result: InferenceResult,
): ClassStatistic[] {
  const raw =
    result.classes ??
    result.class_statistics ??
    result.statistics ??
    [];
  const metadata = raw as unknown as Record<string, unknown>;
  const source = Array.isArray(raw)
    ? raw
    : Array.isArray(metadata.classes)
      ? metadata.classes
      : [];

  return source.map((item) => {
    const value = item as unknown as Record<string, unknown>;
    return {
      ...value,
      class_id: value.class_id ?? value.id,
      class_name: value.class_name ?? value.name ?? value.label,
    } as ClassStatistic;
  });
}

function getHasForeground(result: InferenceResult): boolean | undefined {
  if (typeof result.has_foreground === "boolean") {
    return result.has_foreground;
  }
  const metadata = result.class_statistics as unknown as Record<string, unknown> | undefined;
  if (metadata && typeof metadata.has_foreground === "boolean") {
    return metadata.has_foreground;
  }
  const parameters = result.parameters as Record<string, unknown> | undefined;
  if (parameters && typeof parameters.has_foreground === "boolean") {
    return parameters.has_foreground;
  }
  return undefined;
}

function getEmptyMaskReason(result: InferenceResult): string | undefined {
  if (result.empty_mask_reason) return result.empty_mask_reason;
  const metadata = result.class_statistics as unknown as Record<string, unknown> | undefined;
  if (typeof metadata?.empty_mask_reason === "string") {
    return metadata.empty_mask_reason;
  }
  const parameters = result.parameters as Record<string, unknown> | undefined;
  return typeof parameters?.empty_mask_reason === "string"
    ? parameters.empty_mask_reason
    : undefined;
}

function getInferenceTime(
  result: InferenceResult,
): number {
  return Number(
    result.inference_time_ms ??
    result.inference_time ??
    0,
  );
}

function getInstanceClassName(
  classId: number,
  modelName: ModelName,
): string {
  return modelName === "yolo11_seg"
    ? YOLO_CLASSES[classId] || `YOLO class ${classId}`
    : APP_CLASSES[classId] || `Class ${classId}`;
}

export default function ModelResultCard({
  title,
  result,
  modelName = "attention_unet",
}: ModelResultCardProps) {
  if (!result) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <h3 className="font-semibold text-slate-800">
          {title}
        </h3>

        <p className="mt-2 text-sm text-slate-500">
          Belum ada hasil inference.
        </p>
      </div>
    );
  }

  const statistics = getStatistics(result);

  // Statistik semantic mask menggunakan ID aplikasi 0–3.
  const tumorStatistics = statistics.filter((item) => {
    const classId = Number(item.class_id);

    return classId >= 1 && classId <= 3;
  });

  const detectedCount =
    result.detected_classes?.length ??
    tumorStatistics.filter((item) => {
      return Number(
        item.pixel_count ??
        item.pixels ??
        item.area ??
        item.count ??
        0,
      ) > 0;
    }).length;

  const inferenceTime = getInferenceTime(result);
  const hasForeground = getHasForeground(result);
  const emptyMaskReason = getEmptyMaskReason(result);
  const classConfidence = new Map<number, number>();
  for (const instance of result.instances ?? []) {
    const classId = Number(instance.class_id ?? -1);
    const score = Number(instance.confidence ?? instance.score ?? NaN);
    if (
      classId >= 0 &&
      classId <= 2 &&
      Number.isFinite(score) &&
      score >= 0 &&
      score <= 1
    ) {
      classConfidence.set(
        classId,
        Math.max(classConfidence.get(classId) ?? 0, score),
      );
    }
  }
  const topClass = [...classConfidence.entries()]
    .sort((a, b) => b[1] - a[1])[0];

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold text-slate-800">
          {title}
        </h3>

        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
          {modelName === "yolo11_seg"
            ? "YOLO11-Seg"
            : "Attention U-Net"}
        </span>
      </div>

      <div className={`mt-3 rounded-lg border px-3 py-2 text-sm ${
        hasForeground === true
          ? "border-emerald-200 bg-emerald-50 text-emerald-900"
          : hasForeground === false
            ? "border-amber-200 bg-amber-50 text-amber-900"
            : "border-slate-200 bg-slate-50 text-slate-700"
      }`}>
        <p className="font-semibold">
          {hasForeground === true
            ? "Mask contains foreground pixels"
            : hasForeground === false
              ? "No foreground pixels predicted"
              : "Foreground status unavailable"}
        </p>
        {hasForeground !== true && (
          <p className="mt-1 text-xs">
            {emptyMaskReason ||
              "Status foreground tidak tersedia pada metadata hasil ini; jangan menganggap mask berisi tumor."}
          </p>
        )}
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3">
        <div className="rounded-lg bg-slate-50 p-3">
          <p className="text-xs text-slate-500">
            Inference time
          </p>

          <p className="mt-1 text-lg font-bold text-slate-900">
            {inferenceTime.toFixed(2)} ms
          </p>
        </div>

        <div className="rounded-lg bg-slate-50 p-3">
          <p className="text-xs text-slate-500">
            Detected classes
          </p>

          <p className="mt-1 text-lg font-bold text-slate-900">
            {detectedCount}
          </p>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-indigo-100 bg-indigo-50/60 p-3">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-indigo-900">
          Tumor classification
        </h4>
        {modelName === "yolo11_seg" ? (
          topClass ? (
            <>
              <p className="mt-2 text-sm font-semibold text-slate-900">
                Predicted class: {YOLO_CLASSES[topClass[0]]}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                Highest instance confidence: {(topClass[1] * 100).toFixed(1)}%
              </p>
              <div className="mt-3 space-y-2">
                {[0, 1, 2].map((classId) => {
                  const score = classConfidence.get(classId);
                  return (
                    <div key={classId} className="flex items-center justify-between text-xs">
                      <span className="text-slate-700">{YOLO_CLASSES[classId]}</span>
                      <span className="font-semibold text-slate-800">
                        {score === undefined ? "No instance" : `${(score * 100).toFixed(1)}%`}
                      </span>
                    </div>
                  );
                })}
              </div>
              <p className="mt-2 text-[11px] text-slate-500">
                Confidence diambil dari instance YOLO tertinggi per kelas; bukan probabilitas classifier terkalibrasi.
              </p>
            </>
          ) : (
            <p className="mt-2 text-xs text-slate-600">
              Classification unavailable: YOLO tidak menghasilkan instance dengan confidence yang dapat ditampilkan. Mask kosong tidak ditafsirkan sebagai bukti tidak ada tumor.
            </p>
          )
        ) : (
          <p className="mt-2 text-xs text-slate-600">
            Attention U-Net menghasilkan foreground probability biner, bukan prediksi kelas Glioma, Meningioma, atau Pituitary.
          </p>
        )}
      </div>

      <div className="mt-4">
        <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Class statistics
        </h4>

        <div className="space-y-2">
          {tumorStatistics.map((item, index) => {
            const classId = Number(item.class_id);

            const className =
              item.class_name ||
              item.name ||
              APP_CLASSES[classId] ||
              `Class ${classId}`;

            const pixels = Number(
              item.pixel_count ??
              item.pixels ??
              item.area ??
              item.count ??
              0,
            );

            const percentage = Number(
              item.percentage ?? 0,
            );

            return (
              <div
                key={`${classId}-${index}`}
                className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2"
              >
                <div>
                  <p className="text-sm font-medium text-slate-700">
                    {className}
                  </p>

                  <p className="text-xs text-slate-500">
                    {pixels.toLocaleString("id-ID")} pixels
                  </p>
                </div>

                <span className="text-sm font-semibold text-slate-800">
                  {percentage.toFixed(2)}%
                </span>
              </div>
            );
          })}

          {tumorStatistics.length === 0 && (
            <p className="text-sm text-slate-500">
              Statistik kelas tidak tersedia pada respons backend.
            </p>
          )}
        </div>
      </div>

      {modelName === "yolo11_seg" && (
        <div className="mt-4">
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            YOLO instances (
            {result.instance_count ??
              result.instances?.length ??
              0}
            )
          </h4>

          <div className="space-y-2">
            {result.instances?.map((instance, index) => {
              const originalClassId = Number(
                instance.class_id ?? -1,
              );

              const className =
                instance.class_name ||
                getInstanceClassName(
                  originalClassId,
                  modelName,
                );

              const confidence = Number(
                instance.confidence ?? 0,
              );

              const box = instance.bounding_box;

              return (
                <div
                  key={`${instance.instance_id ?? index}-${originalClassId}`}
                  className="rounded-lg bg-slate-50 px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-medium text-slate-700">
                        {className}
                      </p>

                      <p className="text-xs text-slate-500">
                        YOLO class ID: {originalClassId}
                        {instance.application_class_id !== undefined
                          ? ` · App ID: ${instance.application_class_id}`
                          : ""}
                      </p>
                    </div>

                    <span className="text-sm font-semibold text-slate-800">
                      {(confidence * 100).toFixed(1)}%
                    </span>
                  </div>

                  {box && (
                    <p className="mt-1 text-xs text-slate-500">
                      Bounding box:{" "}
                      {[
                        box.x1,
                        box.y1,
                        box.x2,
                        box.y2,
                      ]
                        .map((value) =>
                          Number(value).toFixed(1),
                        )
                        .join(", ")}
                    </p>
                  )}
                </div>
              );
            })}

            {(!result.instances ||
              result.instances.length === 0) && (
              <p className="text-sm text-slate-500">
                Tidak ditemukan instance tumor.
              </p>
            )}
          </div>
        </div>
      )}

      {result.diagnostics && (
        <details className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <summary className="cursor-pointer text-xs font-semibold text-slate-600">
            Inference diagnostics
          </summary>
          <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-[11px] text-slate-600">
            {JSON.stringify(result.diagnostics, null, 2)}
          </pre>
        </details>
      )}
    </section>
  );
}
