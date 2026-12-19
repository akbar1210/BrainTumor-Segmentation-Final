
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import { useAuth } from "../context/AuthContext";

import SegmentationViewer from "../components/segmentation/SegmentationViewer";

import {
  getPatients,
  getPatientMRI,
  getMRIImageBlob,
  getSegmentationHistory,
  getSegmentationDetail,
  createInferenceJob,
  getInferenceJob,
  createEvaluation,
  getImageEvaluations,
  getEvaluationDetail,
} from "../services/segmentationApi";

import {
  TUMOR_CLASSES,
} from "../types/segmentation";

import type {
  PatientSummary,
  MRIImage,
  ModelName,
} from "../types/segmentation";

import type {
  SegmentationRecord,
  SegmentationDetail,
} from "../types/segmentationStorage";

import type {
  EvaluationRecord,
  SingleModelEvaluation,
  ClassEvaluationMetric,
} from "../types/segmentationApi";

/* =========================================================
   CONSTANTS
========================================================= */

const MODEL_LABELS: Record<ModelName, string> = {
  attention_unet: "Attention U-Net",
  yolo11_seg: "YOLO11-Seg",
  combined: "Ensemble",
};

const TUMOR_CLASS_IDS = [1, 2, 3] as const;

/* =========================================================
   HELPERS
========================================================= */

function getMRIName(image: MRIImage): string {
  return (
    image.original_filename ||
    image.filename ||
    image.stored_filename ||
    image.file_name ||
    `MRI ${image.id.slice(0, 8)}`
  );
}

function formatDate(value?: string | null): string {
  if (!value) return "-";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString("id-ID");
}

function formatNumber(
  value: number | null | undefined,
  digits = 4,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "N/A";
  }

  return value.toFixed(digits);
}

function formatMilliseconds(
  value: number | null | undefined,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "N/A";
  }

  return `${value.toFixed(2)} ms`;
}

function getErrorMessage(
  error: unknown,
  fallback: string,
): string {
  if (
    error &&
    typeof error === "object" &&
    "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: unknown;
          };
        };
      }
    ).response;

    const detail = response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }
  }

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}

function getModelEvaluation(
  record: EvaluationRecord | null,
  model: ModelName,
): SingleModelEvaluation | null {
  if (!record) return null;

  return (
    record.evaluation_data?.models?.[model] ?? null
  );
}

function getGroundTruthRecords(
  records: SegmentationRecord[],
): SegmentationRecord[] {
  return records.filter(
    (record) =>
      record.model_name === "manual" &&
      (
        record.result_type === "manual" ||
        record.result_type === "edited"
      ),
  );
}

function getPredictionRecords(
  records: SegmentationRecord[],
): SegmentationRecord[] {
  return records.filter(
    (record) =>
      record.result_type === "prediction" &&
      (
        record.model_name === "attention_unet" ||
        record.model_name === "yolo11_seg"
      ),
  );
}

function getRecordLabel(
  record: SegmentationRecord,
): string {
  const model =
    record.model_name === "manual"
      ? "Manual annotation"
      : MODEL_LABELS[
          record.model_name as ModelName
        ] ?? record.model_name;

  return (
    `${model} · ${record.result_type}` +
    ` · v${record.version}` +
    ` · ${formatDate(record.created_at)}`
  );
}

/* =========================================================
   SMALL COMPONENTS
========================================================= */

function MetricValue({
  label,
  value,
}: {
  label: string;
  value: number | null | undefined;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-xs font-medium text-slate-500">
        {label}
      </p>

      <p className="mt-2 text-xl font-bold text-slate-900 tabular-nums">
        {formatNumber(value)}
      </p>
    </div>
  );
}

function ModelMetricCard({
  model,
  evaluation,
}: {
  model: ModelName;
  evaluation: SingleModelEvaluation | null;
}) {
  const metrics = evaluation?.metrics;
  const prediction = evaluation?.prediction;

  const macro = metrics?.macro_average;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-slate-900">
            {MODEL_LABELS[model]}
          </h3>

          <p className="mt-1 text-sm text-slate-500">
            Evaluation metrics
          </p>
        </div>

        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
          {metrics ? "EVALUATED" : "NO DATA"}
        </span>
      </div>

      {!metrics ? (
        <p className="mt-5 text-sm text-slate-500">
          Belum ada hasil evaluasi untuk model ini.
        </p>
      ) : (
        <>
          <div className="mt-5 grid grid-cols-2 gap-3">
            <MetricValue
              label="Dice"
              value={macro?.dice}
            />

            <MetricValue
              label="IoU"
              value={macro?.iou}
            />

            <MetricValue
              label="Precision"
              value={macro?.precision}
            />

            <MetricValue
              label="Recall"
              value={macro?.recall}
            />

            <MetricValue
              label="Specificity"
              value={macro?.specificity}
            />

            <MetricValue
              label="Pixel accuracy"
              value={metrics.pixel_accuracy}
            />
          </div>

          <div className="mt-4 rounded-xl bg-slate-50 p-4">
            <p className="text-xs font-medium text-slate-500">
              Inference time
            </p>

            <p className="mt-1 text-lg font-bold text-slate-900">
              {formatMilliseconds(
                prediction?.inference_time_ms,
              )}
            </p>
          </div>
        </>
      )}
    </section>
  );
}

function ClassMetricsTable({
  title,
  metrics,
  binaryForeground = false,
}: {
  title: string;
  metrics: ClassEvaluationMetric[];
  binaryForeground?: boolean;
}) {
  // Attention U-Net's saved mask is binary (background/foreground).
  // Its class_id=1 must never be rendered as Glioma. YOLO remains
  // semantic and uses the three tumor class IDs.
  const tumorMetrics = binaryForeground
    ? metrics.filter((item) => item.class_id === 1)
    : metrics.filter((item) =>
        TUMOR_CLASS_IDS.includes(item.class_id as 1 | 2 | 3),
      );

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h3 className="font-bold text-slate-900">
        {title}
      </h3>

      <p className="mt-1 text-sm text-slate-500">
        Metrik per kelas tumor.
      </p>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full min-w-[700px] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-500">
              <th className="px-3 py-3">Class</th>
              <th className="px-3 py-3">Dice</th>
              <th className="px-3 py-3">IoU</th>
              <th className="px-3 py-3">Precision</th>
              <th className="px-3 py-3">Recall</th>
              <th className="px-3 py-3">Specificity</th>
            </tr>
          </thead>

          <tbody>
            {tumorMetrics.map((item) => (
              <tr
                key={item.class_id}
                className="border-b border-slate-100 last:border-0"
              >
                <td className="px-3 py-3 font-semibold text-slate-800">
                  {binaryForeground
                    ? "Tumor foreground (binary)"
                    : item.class_name ||
                      TUMOR_CLASSES[
                        item.class_id as 0 | 1 | 2 | 3
                      ]}
                </td>

                <td className="px-3 py-3 tabular-nums">
                  {formatNumber(item.dice)}
                </td>

                <td className="px-3 py-3 tabular-nums">
                  {formatNumber(item.iou)}
                </td>

                <td className="px-3 py-3 tabular-nums">
                  {formatNumber(item.precision)}
                </td>

                <td className="px-3 py-3 tabular-nums">
                  {formatNumber(item.recall)}
                </td>

                <td className="px-3 py-3 tabular-nums">
                  {formatNumber(item.specificity)}
                </td>
              </tr>
            ))}

            {tumorMetrics.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="px-3 py-6 text-center text-slate-500"
                >
                  Data metrik kelas belum tersedia.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/* =========================================================
   CONFUSION MATRIX
   Backend structure:
   {
     labels: [...],
     rows: [...],
     row_definition: "ground_truth",
     column_definition: "prediction"
   }
========================================================= */

function ConfusionMatrix({
  title,
  value,
}: {
  title: string;
  value: Record<string, unknown> | undefined;
}) {
  if (!value) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h3 className="font-bold text-slate-900">
          {title}
        </h3>

        <p className="mt-3 text-sm text-slate-500">
          Confusion matrix belum tersedia.
        </p>
      </section>
    );
  }

  const rowsCandidate = value.rows;

  const matrix = Array.isArray(rowsCandidate)
    ? rowsCandidate
    : null;

  const labelsCandidate = value.labels;

  const labels = Array.isArray(labelsCandidate)
    ? labelsCandidate.map(String)
    : [
        "Background",
        "Glioma",
        "Meningioma",
        "Pituitary",
      ];

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h3 className="font-bold text-slate-900">
        {title}
      </h3>

      <p className="mt-1 text-sm text-slate-500">
        Baris = ground truth, kolom = prediction.
      </p>

      {!matrix ? (
        <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
          Format data confusion matrix tidak valid atau belum tersedia.
        </p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full border-collapse text-center text-xs">
            <thead>
              <tr>
                <th className="border border-slate-200 bg-slate-50 p-2">
                  GT / Pred
                </th>

                {labels.map((label, index) => (
                  <th
                    key={`${label}-${index}`}
                    className="border border-slate-200 bg-slate-50 p-2"
                  >
                    {label}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>
              {matrix.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  <th className="border border-slate-200 bg-slate-50 p-2 text-left">
                    {labels[rowIndex] ?? `Class ${rowIndex}`}
                  </th>

                  {Array.isArray(row) ? (
                    row.map((cell, columnIndex) => (
                      <td
                        key={columnIndex}
                        className="border border-slate-200 p-3 font-semibold tabular-nums"
                      >
                        {typeof cell === "number"
                          ? cell.toLocaleString("id-ID")
                          : String(cell)}
                      </td>
                    ))
                  ) : (
                    <td className="border border-slate-200 p-3">
                      -
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/* =========================================================
   MAIN PAGE
========================================================= */

export default function ModelComparisonPage() {
  const { user } = useAuth();

  const role = user?.role ?? "";

  const canRunInference =
    role === "admin" ||
    role === "researcher" || role === "examiner";

  const canEvaluate =
    role === "admin" ||
    role === "researcher" || role === "examiner" ||
    role === "annotator";

  /* -------------------------------------------------------
     PATIENT AND MRI STATE
  ------------------------------------------------------- */

  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [selectedPatient, setSelectedPatient] = useState("");

  const [mriImages, setMriImages] = useState<MRIImage[]>([]);
  const [selectedMRI, setSelectedMRI] = useState("");

  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  const [loadingPatients, setLoadingPatients] = useState(false);
  const [loadingMRI, setLoadingMRI] = useState(false);
  const [loadingPreview, setLoadingPreview] = useState(false);

  /* -------------------------------------------------------
     SEGMENTATION HISTORY
  ------------------------------------------------------- */

  const [history, setHistory] = useState<SegmentationRecord[]>([]);
  const [groundTruthId, setGroundTruthId] = useState("");
  const [attentionPredictionId, setAttentionPredictionId] = useState("");
  const [yoloPredictionId, setYoloPredictionId] = useState("");

  const [loadingHistory, setLoadingHistory] = useState(false);

  /* -------------------------------------------------------
     INFERENCE STATE
  ------------------------------------------------------- */

  const [confidence, setConfidence] = useState(() => {
    const value = Number(localStorage.getItem("bts_default_yolo_confidence"));
    return Number.isFinite(value) && value >= 0.01 && value <= 1 ? value : 0.25;
  });
  const [loadingInference, setLoadingInference] = useState(false);

  /* -------------------------------------------------------
     EVALUATION STATE
  ------------------------------------------------------- */

  const [evaluations, setEvaluations] = useState<EvaluationRecord[]>([]);
  const [selectedEvaluationId, setSelectedEvaluationId] = useState("");

  const [activeEvaluation, setActiveEvaluation] =
    useState<EvaluationRecord | null>(null);

  const [loadingEvaluation, setLoadingEvaluation] = useState(false);
  const [loadingEvaluationHistory, setLoadingEvaluationHistory] =
    useState(false);

  /* -------------------------------------------------------
     MASK VISUALIZATION
  ------------------------------------------------------- */

  const [groundTruthMask, setGroundTruthMask] = useState<string | null>(null);
  const [attentionMask, setAttentionMask] = useState<string | null>(null);
  const [yoloMask, setYoloMask] = useState<string | null>(null);

  /* -------------------------------------------------------
     GENERAL STATE
  ------------------------------------------------------- */

  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const [loadingDetail, setLoadingDetail] = useState(false);

  /* -------------------------------------------------------
     DERIVED DATA
  ------------------------------------------------------- */

  const selectedImage = useMemo(
    () =>
      mriImages.find((image) => image.id === selectedMRI) ?? null,
    [mriImages, selectedMRI],
  );

  const groundTruthRecords = useMemo(
    () => getGroundTruthRecords(history),
    [history],
  );

  const predictionRecords = useMemo(
    () => getPredictionRecords(history),
    [history],
  );

  const selectedGroundTruth = useMemo(
    () =>
      groundTruthRecords.find(
        (record) => record.id === groundTruthId,
      ) ?? null,
    [groundTruthRecords, groundTruthId],
  );

  const activeAttentionEvaluation = getModelEvaluation(
    activeEvaluation,
    "attention_unet",
  );

  const activeYOLOEvaluation = getModelEvaluation(
    activeEvaluation,
    "yolo11_seg",
  );

  const isBusy =
    loadingPatients ||
    loadingMRI ||
    loadingPreview ||
    loadingHistory ||
    loadingInference ||
    loadingEvaluation ||
    loadingEvaluationHistory ||
    loadingDetail;

  /* =======================================================
     LOAD PATIENTS
  ======================================================= */

  const loadPatients = useCallback(async () => {
    setLoadingPatients(true);
    setError(null);

    try {
      const data = await getPatients();

      setPatients(data);

      if (data.length === 0) {
        setMessage(
          "Belum ada pasien yang dapat diakses oleh akun ini.",
        );
      }
    } catch (err) {
      setError(
        getErrorMessage(err, "Gagal mengambil daftar pasien."),
      );
    } finally {
      setLoadingPatients(false);
    }
  }, []);

  useEffect(() => {
    void loadPatients();
  }, [loadPatients]);

  /* =======================================================
     LOAD MRI WHEN PATIENT CHANGES
  ======================================================= */

  useEffect(() => {
    let cancelled = false;

    async function loadMRI() {
      setMriImages([]);
      setSelectedMRI("");
      setHistory([]);
      setEvaluations([]);
      setActiveEvaluation(null);
      setSelectedEvaluationId("");
      setPreviewUrl(null);

      if (!selectedPatient) return;

      setLoadingMRI(true);
      setError(null);

      try {
        const data = await getPatientMRI(selectedPatient);

        if (cancelled) return;

        setMriImages(data);

        if (data.length === 0) {
          setMessage("Pasien ini belum memiliki gambar MRI.");
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            getErrorMessage(err, "Gagal mengambil daftar MRI."),
          );
        }
      } finally {
        if (!cancelled) {
          setLoadingMRI(false);
        }
      }
    }

    void loadMRI();

    return () => {
      cancelled = true;
    };
  }, [selectedPatient]);

  /* =======================================================
     LOAD MRI PREVIEW
  ======================================================= */

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;

    async function loadPreview() {
      setPreviewUrl(null);

      if (!selectedMRI) return;

      setLoadingPreview(true);

      try {
        const blob = await getMRIImageBlob(selectedMRI);

        if (cancelled) return;

        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
      } catch (err) {
        if (!cancelled) {
          setError(
            getErrorMessage(err, "Gagal memuat preview MRI."),
          );
        }
      } finally {
        if (!cancelled) {
          setLoadingPreview(false);
        }
      }
    }

    void loadPreview();

    return () => {
      cancelled = true;

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [selectedMRI]);

  /* =======================================================
     LOAD SEGMENTATION HISTORY
  ======================================================= */

  const loadHistory = useCallback(async () => {
    if (!selectedMRI) {
      setHistory([]);
      return;
    }

    setLoadingHistory(true);

    try {
      const data = await getSegmentationHistory(selectedMRI);

      setHistory(data);

      setGroundTruthId((current) =>
        data.some((item) => item.id === current)
          ? current
          : "",
      );

      setAttentionPredictionId((current) =>
        data.some(
          (item) =>
            item.id === current &&
            item.model_name === "attention_unet" &&
            item.result_type === "prediction",
        )
          ? current
          : "",
      );

      setYoloPredictionId((current) =>
        data.some(
          (item) =>
            item.id === current &&
            item.model_name === "yolo11_seg" &&
            item.result_type === "prediction",
        )
          ? current
          : "",
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Gagal mengambil riwayat segmentasi.",
        ),
      );
    } finally {
      setLoadingHistory(false);
    }
  }, [selectedMRI]);

  useEffect(() => {
    setHistory([]);
    setGroundTruthId("");
    setAttentionPredictionId("");
    setYoloPredictionId("");

    setEvaluations([]);
    setSelectedEvaluationId("");
    setActiveEvaluation(null);

    setGroundTruthMask(null);
    setAttentionMask(null);
    setYoloMask(null);

    if (selectedMRI) {
      void loadHistory();
    }
  }, [selectedMRI, loadHistory]);

  /* =======================================================
     LOAD EVALUATION HISTORY
  ======================================================= */

  const loadEvaluationHistory = useCallback(async () => {
    if (!selectedMRI) {
      setEvaluations([]);
      return;
    }

    setLoadingEvaluationHistory(true);

    try {
      const data = await getImageEvaluations(selectedMRI);

      setEvaluations(data);

      setSelectedEvaluationId((current) =>
        data.some((item) => item.id === current)
          ? current
          : data[0]?.id ?? "",
      );

      if (data.length === 0) {
        setActiveEvaluation(null);
      }
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Gagal mengambil riwayat evaluasi.",
        ),
      );
    } finally {
      setLoadingEvaluationHistory(false);
    }
  }, [selectedMRI]);

  useEffect(() => {
    if (selectedMRI) {
      void loadEvaluationHistory();
    }
  }, [selectedMRI, loadEvaluationHistory]);

  /* =======================================================
     RUN BOTH MODELS AND SAVE PREDICTIONS
  ======================================================= */

  async function handleRunBothModels() {
    if (!selectedMRI) {
      setError("Pilih MRI terlebih dahulu.");
      return;
    }

    if (!canRunInference) {
      setError("Role akun ini tidak memiliki izin menjalankan inference.");
      return;
    }

    setError(null);
    setMessage(null);
    setLoadingInference(true);

    try {
      const job = await createInferenceJob({
        image_id: selectedMRI,
        requested_model: "both",
        confidence,
      });

      let current = job;
      for (let attempt = 0; attempt < 1800; attempt += 1) {
        if (current.status === "completed") break;
        if (current.status === "failed" || current.status === "cancelled") {
          throw new Error(current.error_message || `Inference ${current.status}.`);
        }
        await new Promise<void>((resolve) => window.setTimeout(resolve, 1500));
        current = await getInferenceJob(job.id);
      }

      if (current.status !== "completed") {
        throw new Error("Inference belum selesai. Periksa terminal worker dan daftar job sebelum mencoba ulang.");
      }

      const resultIds = current.result_ids ?? [];
      if (resultIds.length === 0) {
        throw new Error("Worker menyelesaikan job tanpa menghasilkan record segmentasi.");
      }

      const details = await Promise.all(resultIds.map((id) => getSegmentationDetail(id)));
      const attention = details.find((item) => item.model_name === "attention_unet");
      const yolo = details.find((item) => item.model_name === "yolo11_seg");

      if (!attention?.mask_png_base64 || !yolo?.mask_png_base64) {
        throw new Error("Hasil kedua model tidak lengkap atau file mask tidak dapat dibaca.");
      }

      setAttentionPredictionId(attention.id);
      setYoloPredictionId(yolo.id);
      setAttentionMask(attention.mask_png_base64);
      setYoloMask(yolo.mask_png_base64);

      await loadHistory();
      await loadEvaluationHistory();

      setMessage("Attention U-Net dan YOLO11-Seg berhasil dijalankan oleh worker. Kedua hasil tersimpan otomatis; pilih ground truth untuk menghitung metrik evaluasi.");
    } catch (err) {
      setError(getErrorMessage(err, "Gagal menjalankan perbandingan kedua model."));
    } finally {
      setLoadingInference(false);
    }
  }

  /* =======================================================
     EVALUATE SAVED PREDICTIONS
  ======================================================= */

  async function handleEvaluate() {
    if (!selectedMRI) {
      setError("Pilih MRI terlebih dahulu.");
      return;
    }

    if (!canEvaluate) {
      setError(
        "Role akun ini tidak memiliki izin evaluasi.",
      );
      return;
    }

    if (!selectedGroundTruth) {
      setError(
        "Pilih anotasi manual atau edited sebagai ground truth.",
      );
      return;
    }

    const predictionIds = [
      attentionPredictionId,
      yoloPredictionId,
    ].filter(Boolean);

    if (predictionIds.length === 0) {
      setError(
        "Pilih minimal satu hasil prediksi untuk dievaluasi.",
      );
      return;
    }

    if (new Set(predictionIds).size !== predictionIds.length) {
      setError(
        "Hasil prediksi tidak boleh menggunakan ID yang sama.",
      );
      return;
    }

    setError(null);
    setMessage(null);
    setLoadingEvaluation(true);

    try {
      const details = await Promise.all([
        getSegmentationDetail(groundTruthId),
        ...predictionIds.map((id) =>
          getSegmentationDetail(id),
        ),
      ]);

      const groundTruthDetail = details[0];

      if (!groundTruthDetail?.mask_png_base64) {
        throw new Error(
          "Mask ground truth tidak ditemukan.",
        );
      }

      const attentionDetail =
        predictionIds.includes(attentionPredictionId)
          ? details[
              1 +
                predictionIds.indexOf(
                  attentionPredictionId,
                )
            ]
          : null;

      const yoloDetail =
        predictionIds.includes(yoloPredictionId)
          ? details[
              1 +
                predictionIds.indexOf(yoloPredictionId)
            ]
          : null;

      const predictionDetails = details.slice(1);

      if (
        predictionDetails.some(
          (item) => !item?.mask_png_base64,
        )
      ) {
        throw new Error(
          "Salah satu mask prediksi tidak ditemukan.",
        );
      }

      const record = await createEvaluation({
        image_id: selectedMRI,
        ground_truth_result_id: groundTruthId,
        prediction_result_ids: predictionIds,
      });

      setActiveEvaluation(record);
      setSelectedEvaluationId(record.id);

      setGroundTruthMask(
        groundTruthDetail.mask_png_base64,
      );

      setAttentionMask(
        attentionDetail?.mask_png_base64 ?? null,
      );

      setYoloMask(
        yoloDetail?.mask_png_base64 ?? null,
      );

      await loadEvaluationHistory();

      setMessage(
        "Evaluasi berhasil dibuat dan snapshot hasilnya tersimpan.",
      );
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Evaluasi gagal. Periksa ground truth dan hasil prediksi.",
        ),
      );
    } finally {
      setLoadingEvaluation(false);
    }
  }

  /* =======================================================
     LOAD SAVED EVALUATION DETAIL
  ======================================================= */

  async function handleLoadEvaluation() {
    if (!selectedEvaluationId) {
      setError("Pilih riwayat evaluasi terlebih dahulu.");
      return;
    }

    setLoadingDetail(true);
    setError(null);
    setMessage(null);

    try {
      const record = await getEvaluationDetail(
        selectedEvaluationId,
      );

      setActiveEvaluation(record);

      const gtId =
        record.ground_truth_result_id ??
        record.evaluation_data.ground_truth_result_id;

      const modelResults =
        record.evaluation_data.models ?? {};

      const predictionIds = Object.values(modelResults)
        .map((item) => item?.prediction?.result_id)
        .filter(
          (value): value is string =>
            typeof value === "string",
        );

      const details: SegmentationDetail[] = [];

      if (gtId) {
        details.push(
          await getSegmentationDetail(gtId),
        );
      }

      for (const id of predictionIds) {
        details.push(
          await getSegmentationDetail(id),
        );
      }

      setGroundTruthMask(
        details[0]?.mask_png_base64 ?? null,
      );

      const attentionEvaluation =
        modelResults.attention_unet;

      const yoloEvaluation =
        modelResults.yolo11_seg;

      const attentionIndex = predictionIds.indexOf(
        attentionEvaluation?.prediction?.result_id ?? "",
      );

      const yoloIndex = predictionIds.indexOf(
        yoloEvaluation?.prediction?.result_id ?? "",
      );

      setAttentionMask(
        attentionIndex >= 0
          ? details[1 + attentionIndex]?.mask_png_base64 ?? null
          : null,
      );

      setYoloMask(
        yoloIndex >= 0
          ? details[1 + yoloIndex]?.mask_png_base64 ?? null
          : null,
      );

      setMessage("Riwayat evaluasi berhasil dibuka.");
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Gagal membuka detail evaluasi.",
        ),
      );
    } finally {
      setLoadingDetail(false);
    }
  }

  /* =======================================================
     RENDER
  ======================================================= */

  return (
    <main className="min-h-screen space-y-6 bg-slate-50 px-4 py-6 md:px-8">
      <div className="mx-auto max-w-7xl space-y-6">

        {/* HEADER */}

        <header>
          <p className="text-sm font-semibold text-blue-600">
            BRAIN TUMOR SEGMENTATION / RESEARCH
          </p>

          <h1 className="mt-1 text-2xl font-bold text-slate-900 md:text-3xl">
            Model Comparison & Evaluation
          </h1>

          <p className="mt-2 max-w-3xl text-sm text-slate-500">
            Bandingkan Attention U-Net dan YOLO11-Seg
            menggunakan anotasi manual atau edited sebagai
            ground truth.
          </p>
        </header>

        {/* ROLE INFORMATION */}

        <section className="rounded-xl border border-blue-200 bg-blue-50 p-4">
          <p className="text-sm font-semibold text-blue-900">
            Role: {role || "Unknown"}
          </p>

          <p className="mt-1 text-sm text-blue-800">
            {canRunInference
              ? "Akun ini dapat menjalankan inference dan evaluasi."
              : canEvaluate
                ? "Akun ini dapat mengevaluasi hasil prediksi tersimpan, tetapi tidak dapat menjalankan inference."
                : "Akun ini hanya dapat melihat data dan tidak dapat membuat evaluasi."}
          </p>
        </section>

        {/* PATIENT AND MRI SELECTION */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-slate-900">
                Data Selection
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Pilih pasien dan MRI yang akan dievaluasi.
              </p>
            </div>

            <button
              type="button"
              onClick={() => void loadPatients()}
              disabled={loadingPatients}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {loadingPatients ? "Memuat..." : "Refresh pasien"}
            </button>
          </div>

          <div className="mt-5 grid gap-4 md:grid-cols-2">
            <label className="block">
              <span className="mb-2 block text-sm font-medium text-slate-700">
                Patient
              </span>

              <select
                value={selectedPatient}
                onChange={(event) =>
                  setSelectedPatient(event.target.value)
                }
                disabled={loadingPatients}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
              >
                <option value="">
                  -- Pilih pasien --
                </option>

                {patients.map((patient) => (
                  <option
                    key={patient.id}
                    value={patient.id}
                  >
                    {patient.patient_code ||
                      patient.subject_label ||
                      patient.full_name ||
                      patient.name ||
                      patient.id}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="mb-2 block text-sm font-medium text-slate-700">
                MRI image
              </span>

              <select
                value={selectedMRI}
                onChange={(event) =>
                  setSelectedMRI(event.target.value)
                }
                disabled={!selectedPatient || loadingMRI}
                className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
              >
                <option value="">
                  {loadingMRI
                    ? "Memuat MRI..."
                    : "-- Pilih MRI --"}
                </option>

                {mriImages.map((image) => (
                  <option
                    key={image.id}
                    value={image.id}
                  >
                    {getMRIName(image)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {selectedImage && (
            <div className="mt-4 grid gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-3">
              <div>
                <p className="text-xs text-slate-500">
                  MRI file
                </p>

                <p className="mt-1 break-all font-semibold text-slate-800">
                  {getMRIName(selectedImage)}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">
                  Dimensions
                </p>

                <p className="mt-1 font-semibold text-slate-800">
                  {selectedImage.width && selectedImage.height
                    ? `${selectedImage.width} × ${selectedImage.height}`
                    : "Not available"}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">
                  Segmentation records
                </p>

                <p className="mt-1 font-semibold text-slate-800">
                  {history.length}
                </p>
              </div>
            </div>
          )}
        </section>

        {/* ALERTS */}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {error}
          </div>
        )}

        {message && (
          <div
            role="status"
            className="rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-sm text-green-700"
          >
            {message}
          </div>
        )}

        {/* ORIGINAL MRI */}

        {selectedMRI && (
          <section>
            <h2 className="mb-3 text-lg font-bold text-slate-900">
              Original MRI
            </h2>

            <div className="max-w-3xl">
              <SegmentationViewer
                title="Original MRI"
                imageUrl={previewUrl}
                loading={loadingPreview}
                allowOverlay={false}
              />
            </div>
          </section>
        )}

        {/* RUN INFERENCE */}

        {selectedMRI && canRunInference && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-semibold text-slate-900">
              Run model comparison
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Jalankan kedua model pada MRI yang sama.
              Hasil prediksi akan otomatis disimpan sebagai
              segmentation records.
            </p>

            <div className="mt-5">
              <div className="mb-2 flex items-center justify-between">
                <label className="text-sm font-medium text-slate-700">
                  YOLO11-Seg confidence
                </label>

                <span className="font-semibold text-slate-900">
                  {confidence.toFixed(2)}
                </span>
              </div>

              <input
                type="range"
                min="0.01"
                max="1"
                step="0.01"
                value={confidence}
                onChange={(event) =>
                  setConfidence(Number(event.target.value))
                }
                disabled={loadingInference}
                className="w-full accent-blue-600"
              />

              <p className="mt-1 text-xs text-slate-500">
                Default confidence: 0.25
              </p>
            </div>

            <button
              type="button"
              onClick={() => void handleRunBothModels()}
              disabled={isBusy}
              className="mt-5 w-full rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loadingInference
                ? "Menjalankan dan menyimpan kedua model..."
                : "Run Attention U-Net + YOLO11-Seg"}
            </button>
          </section>
        )}

        {/* SELECT GROUND TRUTH AND PREDICTIONS */}

        {selectedMRI && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold text-slate-900">
                  Evaluation Configuration
                </h2>

                <p className="mt-1 text-sm text-slate-500">
                  Pilih ground truth dan hasil prediksi yang
                  sudah tersimpan.
                </p>
              </div>

              <button
                type="button"
                onClick={() => void loadHistory()}
                disabled={loadingHistory}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {loadingHistory
                  ? "Memuat..."
                  : "Refresh segmentation"}
              </button>
            </div>

            <div className="mt-5 space-y-4">
              <label className="block">
                <span className="mb-2 block text-sm font-medium text-slate-700">
                  Ground truth annotation
                </span>

                <select
                  value={groundTruthId}
                  onChange={(event) =>
                    setGroundTruthId(event.target.value)
                  }
                  disabled={loadingHistory}
                  className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
                >
                  <option value="">
                    -- Pilih manual / edited annotation --
                  </option>

                  {groundTruthRecords.map((record) => (
                    <option
                      key={record.id}
                      value={record.id}
                    >
                      {getRecordLabel(record)}
                    </option>
                  ))}
                </select>

                <span className="mt-1 block text-xs text-slate-500">
                  Ground truth hanya menerima record model
                  manual dengan result type manual atau edited.
                </span>
              </label>

              <div className="grid gap-4 md:grid-cols-2">
                <label className="block">
                  <span className="mb-2 block text-sm font-medium text-slate-700">
                    Attention U-Net prediction
                  </span>

                  <select
                    value={attentionPredictionId}
                    onChange={(event) =>
                      setAttentionPredictionId(
                        event.target.value,
                      )
                    }
                    className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
                  >
                    <option value="">
                      -- Tidak dipilih --
                    </option>

                    {predictionRecords
                      .filter(
                        (record) =>
                          record.model_name === "attention_unet",
                      )
                      .map((record) => (
                        <option
                          key={record.id}
                          value={record.id}
                        >
                          {getRecordLabel(record)}
                        </option>
                      ))}
                  </select>
                </label>

                <label className="block">
                  <span className="mb-2 block text-sm font-medium text-slate-700">
                    YOLO11-Seg prediction
                  </span>

                  <select
                    value={yoloPredictionId}
                    onChange={(event) =>
                      setYoloPredictionId(event.target.value)
                    }
                    className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
                  >
                    <option value="">
                      -- Tidak dipilih --
                    </option>

                    {predictionRecords
                      .filter(
                        (record) =>
                          record.model_name === "yolo11_seg",
                      )
                      .map((record) => (
                        <option
                          key={record.id}
                          value={record.id}
                        >
                          {getRecordLabel(record)}
                        </option>
                      ))}
                  </select>
                </label>
              </div>

              {groundTruthRecords.length === 0 && (
                <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                  Belum ada anotasi manual atau edited untuk
                  MRI ini. Buat anotasi terlebih dahulu melalui
                  Segmentation Workspace.
                </p>
              )}

              {predictionRecords.length === 0 && (
                <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                  Belum ada prediksi tersimpan. Jalankan model
                  terlebih dahulu atau simpan hasil prediksi
                  melalui Segmentation Workspace.
                </p>
              )}

              <button
                type="button"
                onClick={() => void handleEvaluate()}
                disabled={
                  !canEvaluate ||
                  !groundTruthId ||
                  (
                    !attentionPredictionId &&
                    !yoloPredictionId
                  ) ||
                  isBusy
                }
                className="w-full rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loadingEvaluation
                  ? "Menghitung metrik dan menyimpan evaluasi..."
                  : "Evaluate selected predictions"}
              </button>

              {!canEvaluate && (
                <p className="text-xs text-amber-700">
                  Role Viewer tidak memiliki izin membuat
                  evaluasi.
                </p>
              )}
            </div>
          </section>
        )}

        {/* EVALUATION HISTORY */}

        {selectedMRI && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold text-slate-900">
                  Evaluation History
                </h2>

                <p className="mt-1 text-sm text-slate-500">
                  Snapshot evaluasi yang tersimpan di database.
                </p>
              </div>

              <button
                type="button"
                onClick={() => void loadEvaluationHistory()}
                disabled={loadingEvaluationHistory}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {loadingEvaluationHistory
                  ? "Memuat..."
                  : "Refresh history"}
              </button>
            </div>

            {evaluations.length === 0 ? (
              <p className="mt-4 text-sm text-slate-500">
                {loadingEvaluationHistory
                  ? "Memuat riwayat evaluasi..."
                  : "Belum ada evaluasi tersimpan untuk MRI ini."}
              </p>
            ) : (
              <div className="mt-4 flex flex-col gap-3 sm:flex-row">
                <select
                  value={selectedEvaluationId}
                  onChange={(event) =>
                    setSelectedEvaluationId(event.target.value)
                  }
                  className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm"
                >
                  <option value="">
                    -- Pilih evaluasi --
                  </option>

                  {evaluations.map((record) => (
                    <option
                      key={record.id}
                      value={record.id}
                    >
                      {formatDate(record.created_at)} ·{" "}
                      {record.id.slice(0, 8)}
                    </option>
                  ))}
                </select>

                <button
                  type="button"
                  onClick={() => void handleLoadEvaluation()}
                  disabled={!selectedEvaluationId || isBusy}
                  className="rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-700 disabled:opacity-50"
                >
                  {loadingDetail
                    ? "Membuka..."
                    : "Open evaluation"}
                </button>
              </div>
            )}
          </section>
        )}

        {/* EVALUATION RESULT */}

        {activeEvaluation && (
          <>
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">
                    Evaluation Results
                  </h2>

                  <p className="mt-1 text-sm text-slate-500">
                    Snapshot ID: {activeEvaluation.id}
                  </p>
                </div>

                <span className="rounded-full bg-green-100 px-3 py-1 text-xs font-semibold text-green-700">
                  SAVED
                </span>
              </div>

              <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs text-slate-500">
                    Evaluation date
                  </p>

                  <p className="mt-1 text-sm font-semibold text-slate-900">
                    {formatDate(activeEvaluation.created_at)}
                  </p>
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs text-slate-500">
                    Ground truth version
                  </p>

                  <p className="mt-1 text-sm font-semibold text-slate-900">
                    v{activeEvaluation.ground_truth_version}
                  </p>
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs text-slate-500">
                    Image width
                  </p>

                  <p className="mt-1 text-sm font-semibold text-slate-900">
                    {activeAttentionEvaluation?.metrics.image.width ??
                      activeYOLOEvaluation?.metrics.image.width ??
                      "-"}
                  </p>
                </div>

                <div className="rounded-xl bg-slate-50 p-4">
                  <p className="text-xs text-slate-500">
                    Image height
                  </p>

                  <p className="mt-1 text-sm font-semibold text-slate-900">
                    {activeAttentionEvaluation?.metrics.image.height ??
                      activeYOLOEvaluation?.metrics.image.height ??
                      "-"}
                  </p>
                </div>
              </div>
            </section>

            {/* MODEL METRICS */}

            <div className="grid gap-5 lg:grid-cols-2">
              <ModelMetricCard
                model="attention_unet"
                evaluation={activeAttentionEvaluation}
              />

              <ModelMetricCard
                model="yolo11_seg"
                evaluation={activeYOLOEvaluation}
              />
            </div>

            {/* PER-CLASS METRICS */}

            {activeAttentionEvaluation && (
              <ClassMetricsTable
                title="Attention U-Net · Foreground metrics"
                metrics={
                  activeAttentionEvaluation.metrics.class_metrics
                }
                binaryForeground={
                  activeAttentionEvaluation.metrics.evaluation_type ===
                  "binary_foreground_segmentation"
                }
              />
            )}

            {activeYOLOEvaluation && (
              <ClassMetricsTable
                title="YOLO11-Seg · Per-class metrics"
                metrics={
                  activeYOLOEvaluation.metrics.class_metrics
                }
              />
            )}

            {/* CONFUSION MATRIX */}

            <div className="grid gap-5 lg:grid-cols-2">
              {activeAttentionEvaluation && (
                <ConfusionMatrix
                  title="Attention U-Net · Confusion matrix"
                  value={
                    activeAttentionEvaluation.metrics
                      .confusion_matrix
                  }
                />
              )}

              {activeYOLOEvaluation && (
                <ConfusionMatrix
                  title="YOLO11-Seg · Confusion matrix"
                  value={
                    activeYOLOEvaluation.metrics
                      .confusion_matrix
                  }
                />
              )}
            </div>

            {/* MASK VISUALIZATION */}

            {(groundTruthMask ||
              attentionMask ||
              yoloMask) && (
              <section className="space-y-4">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">
                    Segmentation Mask Comparison
                  </h2>

                  <p className="mt-1 text-sm text-slate-500">
                    Visualisasi mask yang digunakan pada
                    evaluasi ini.
                  </p>
                </div>

                {groundTruthMask && (
                  <SegmentationViewer
                    title="Ground Truth"
                    imageUrl={previewUrl}
                    maskBase64={groundTruthMask}
                    loading={loadingPreview}
                  />
                )}

                <div className="grid gap-5 lg:grid-cols-2">
                  {attentionMask && (
                    <SegmentationViewer
                      title="Attention U-Net Prediction"
                      imageUrl={previewUrl}
                      maskBase64={attentionMask}
                      loading={loadingPreview}
                    />
                  )}

                  {yoloMask && (
                    <SegmentationViewer
                      title="YOLO11-Seg Prediction"
                      imageUrl={previewUrl}
                      maskBase64={yoloMask}
                      loading={loadingPreview}
                    />
                  )}
                </div>
              </section>
            )}
          </>
        )}

        {/* CLASS LEGEND */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5">
          <h2 className="font-semibold text-slate-900">
            Semantic class mapping
          </h2>

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                id: 0,
                name: "Background",
                color: "bg-slate-400",
              },
              {
                id: 1,
                name: "Glioma",
                color: "bg-red-500",
              },
              {
                id: 2,
                name: "Meningioma",
                color: "bg-blue-500",
              },
              {
                id: 3,
                name: "Pituitary",
                color: "bg-green-500",
              },
            ].map((item) => (
              <div
                key={item.id}
                className="flex items-center gap-3 rounded-xl bg-slate-50 p-3"
              >
                <span
                  className={`h-4 w-4 rounded ${item.color}`}
                />

                <div>
                  <p className="text-sm font-semibold text-slate-800">
                    {item.name}
                  </p>

                  <p className="text-xs text-slate-500">
                    Class ID {item.id}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

      </div>
    </main>
  );
}
