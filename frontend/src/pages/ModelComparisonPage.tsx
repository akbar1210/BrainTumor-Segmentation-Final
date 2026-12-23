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
} from "../services/segmentationApi";

import {
  TUMOR_CLASSES,
} from "../types/segmentation";

import type {
  PatientSummary,
  MRIImage,
} from "../types/segmentation";

import type {
  SegmentationRecord,
  SegmentationDetail,
} from "../types/segmentationStorage";

/* =========================================================
   MODEL COMPARISON TYPES
========================================================= */

type ModelKey = "attention_unet" | "yolo11_seg";

interface ComparisonPair {
  jobId: string;
  imageId: string;
  createdAt: string;
  attentionRecord: SegmentationRecord | null;
  yoloRecord: SegmentationRecord | null;
}

interface ActiveComparison {
  jobId: string;
  imageId: string;
  status: string;
  errorMessage: string | null;
  createdAt: string;
  attention: SegmentationDetail | null;
  yolo: SegmentationDetail | null;
}

interface ClassStatisticValue {
  class_id?: number;
  class_name?: string;
  pixel_count?: number;
  percentage?: number;
  [key: string]: unknown;
}

interface YOLOInstanceValue {
  instance_id?: number;
  class_id?: number;
  application_class_id?: number;
  class_name?: string;
  confidence?: number;
  pixel_count?: number;
  area_percentage?: number;
  bounding_box?: {
    x1?: number;
    y1?: number;
    x2?: number;
    y2?: number;
  };
  [key: string]: unknown;
}

/* =========================================================
   CONSTANTS AND GENERAL HELPERS
========================================================= */

const MODEL_LABELS: Record<ModelKey, string> = {
  attention_unet: "Attention U-Net",
  yolo11_seg: "YOLO11-Seg",
};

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
  if (!value) return "Tidak tersedia";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString("id-ID");
}

function formatNumber(
  value: number | null | undefined,
  digits = 2,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "Tidak tersedia";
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
    return "Tidak tersedia";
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

function getParameters(
  record: SegmentationRecord | SegmentationDetail | null | undefined,
): Record<string, unknown> {
  if (!record) return {};
  const parameters = record.parameters;
  return parameters && typeof parameters === "object"
    ? parameters as Record<string, unknown>
    : {};
}

function getInferenceJobId(
  record: SegmentationRecord,
): string | null {
  const value = getParameters(record).inference_job_id;
  return typeof value === "string" && value.length > 0
    ? value
    : null;
}

function getModelKey(
  record: SegmentationRecord,
): ModelKey | null {
  const parameters = getParameters(record);
  const value = parameters.model_key;

  if (value === "attention_unet" || value === "yolo11_seg") {
    return value;
  }

  if (
    record.model_name === "attention_unet" ||
    record.model_name === "yolo11_seg"
  ) {
    return record.model_name;
  }

  return null;
}

function getClassStatistics(
  record: SegmentationRecord | SegmentationDetail | null,
): ClassStatisticValue[] {
  if (!record?.class_statistics) return [];

  const raw = record.class_statistics.classes;

  if (!Array.isArray(raw)) return [];

  return raw.filter(
    (item): item is ClassStatisticValue =>
      Boolean(item) && typeof item === "object",
  );
}

function getYOLOInstances(
  record: SegmentationRecord | SegmentationDetail | null,
): YOLOInstanceValue[] {
  if (!record) return [];

  const raw = getParameters(record).instances;

  if (!Array.isArray(raw)) return [];

  return raw.filter(
    (item): item is YOLOInstanceValue =>
      Boolean(item) && typeof item === "object",
  );
}

function getModelArea(
  record: SegmentationRecord | SegmentationDetail | null,
): {
  pixels: number | null;
  percentage: number | null;
} | null {
  const classes = getClassStatistics(record);

  if (classes.length === 0) return null;

  const foreground = classes.filter(
    (item) => Number(item.class_id) !== 0,
  );

  const pixelValues = foreground
    .map((item) => item.pixel_count)
    .filter(
      (value): value is number =>
        typeof value === "number" &&
        Number.isFinite(value) &&
        value >= 0,
    );

  const percentageValues = foreground
    .map((item) => item.percentage)
    .filter(
      (value): value is number =>
        typeof value === "number" &&
        Number.isFinite(value) &&
        value >= 0,
    );

  if (pixelValues.length > 0) {
    const pixels = pixelValues.reduce(
      (total, value) => total + value,
      0,
    );

    // YOLO class statistics include foreground and background classes;
    // Attention U-Net stores background plus binary foreground. Sum the
    // supplied foreground percentages, which remain valid for both schemas.
    let percentage = percentageValues.length > 0
      ? percentageValues.reduce((total, value) => total + value, 0)
      : null;

    if (percentage === null && record) {
      const imageMetadata = getParameters(record).image;
      if (
        imageMetadata &&
        typeof imageMetadata === "object"
      ) {
        const dimensions = imageMetadata as Record<string, unknown>;
        const width = Number(dimensions.width);
        const height = Number(dimensions.height);
        const totalPixels = width * height;

        if (Number.isFinite(totalPixels) && totalPixels > 0) {
          percentage = (pixels / totalPixels) * 100;
        }
      }
    }

    return { pixels, percentage };
  }

  if (percentageValues.length > 0) {
    return {
      pixels: null,
      percentage: percentageValues.reduce(
        (total, value) => total + value,
        0,
      ),
    };
  }

  return null;
}

function getYOLOConfidenceSummary(
  record: SegmentationRecord | SegmentationDetail | null,
): {
  count: number;
  highest: number | null;
  average: number | null;
} {
  const instances = getYOLOInstances(record);

  const confidences = instances
    .map((instance) => instance.confidence)
    .filter(
      (value): value is number =>
        typeof value === "number" &&
        Number.isFinite(value),
    );

  return {
    count: instances.length,
    highest: confidences.length > 0
      ? Math.max(...confidences)
      : null,
    average: confidences.length > 0
      ? confidences.reduce((sum, value) => sum + value, 0) /
        confidences.length
      : null,
  };
}

function getYOLOClassCounts(
  record: SegmentationRecord | SegmentationDetail | null,
): Array<{ name: string; count: number }> {
  const instances = getYOLOInstances(record);
  const counts = new Map<string, number>();

  for (const instance of instances) {
    const className =
      typeof instance.class_name === "string"
        ? instance.class_name
        : typeof instance.application_class_id === "number"
          ? TUMOR_CLASSES[
              instance.application_class_id as 0 | 1 | 2 | 3
            ] ?? "Unknown"
          : "Unknown";

    counts.set(className, (counts.get(className) ?? 0) + 1);
  }

  return Array.from(counts.entries()).map(([name, count]) => ({
    name,
    count,
  }));
}

function buildComparisonPairs(
  records: SegmentationRecord[],
): ComparisonPair[] {
  const groups = new Map<
    string,
    {
      imageId: string;
      createdAt: string;
      attention: SegmentationRecord | null;
      yolo: SegmentationRecord | null;
    }
  >();

  for (const record of records) {
    if (record.result_type !== "prediction") continue;

    const jobId = getInferenceJobId(record);
    const modelKey = getModelKey(record);

    // A pair is only valid when both model records were saved by
    // the same inference job. Legacy records without a job ID are
    // deliberately excluded rather than paired by timestamp.
    if (!jobId || !modelKey) continue;

    const current = groups.get(jobId) ?? {
      imageId: record.image_id,
      createdAt: record.created_at,
      attention: null,
      yolo: null,
    };

    if (current.imageId !== record.image_id) continue;

    if (modelKey === "attention_unet") {
      current.attention = record;
    } else {
      current.yolo = record;
    }

    if (
      new Date(record.created_at).getTime() >
      new Date(current.createdAt).getTime()
    ) {
      current.createdAt = record.created_at;
    }

    groups.set(jobId, current);
  }

  return Array.from(groups.entries())
    .filter(([, value]) => value.attention && value.yolo)
    .map(([jobId, value]) => ({
      jobId,
      imageId: value.imageId,
      createdAt: value.createdAt,
      attentionRecord: value.attention,
      yoloRecord: value.yolo,
    }))
    .sort(
      (a, b) =>
        new Date(b.createdAt).getTime() -
        new Date(a.createdAt).getTime(),
    );
}

function getDetectionClassLabel(
  instance: YOLOInstanceValue,
): string {
  if (
    typeof instance.class_name === "string" &&
    instance.class_name.trim()
  ) {
    return instance.class_name;
  }

  if (typeof instance.application_class_id === "number") {
    return (
      TUMOR_CLASSES[
        instance.application_class_id as 0 | 1 | 2 | 3
      ] ?? "Unknown"
    );
  }

  return "Tidak tersedia";
}

function getUnpairedPredictionRecords(
  records: SegmentationRecord[],
  pairs: ComparisonPair[],
): SegmentationRecord[] {
  const pairedIds = new Set<string>();

  for (const pair of pairs) {
    if (pair.attentionRecord) pairedIds.add(pair.attentionRecord.id);
    if (pair.yoloRecord) pairedIds.add(pair.yoloRecord.id);
  }

  return records
    .filter(
      (record) =>
        record.result_type === "prediction" &&
        (record.model_name === "attention_unet" ||
          record.model_name === "yolo11_seg") &&
        !pairedIds.has(record.id),
    )
    .sort(
      (a, b) =>
        new Date(b.created_at).getTime() -
        new Date(a.created_at).getTime(),
    );
}

/* =========================================================
   SMALL PRESENTATION COMPONENTS
========================================================= */

function StatusPill({
  status,
}: {
  status: "success" | "warning" | "danger" | "neutral";
}) {
  const classes = {
    success: "bg-green-100 text-green-800",
    warning: "bg-amber-100 text-amber-800",
    danger: "bg-red-100 text-red-800",
    neutral: "bg-slate-100 text-slate-700",
  };

  const labels = {
    success: "COMPLETED",
    warning: "PARTIAL",
    danger: "FAILED",
    neutral: "NOT AVAILABLE",
  };

  return (
    <span
      className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-bold tracking-wide ${classes[status]}`}
    >
      {labels[status]}
    </span>
  );
}

function SummaryCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string;
  detail?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
        {label}
      </p>
      <p className="mt-2 break-words text-xl font-bold text-slate-900 tabular-nums">
        {value}
      </p>
      {detail && (
        <p className="mt-1 text-xs text-slate-500">
          {detail}
        </p>
      )}
    </div>
  );
}

function ModelStatusCard({
  model,
  record,
  missingStatus,
  errorMessage,
}: {
  model: ModelKey;
  record: SegmentationDetail | null;
  missingStatus: "warning" | "danger" | "neutral";
  errorMessage: string | null;
}) {
  const status = record ? "success" : missingStatus;
  const area = getModelArea(record);

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-lg font-bold text-slate-900">
          {MODEL_LABELS[model]}
        </h3>
        <StatusPill status={status} />
      </div>

      {record ? (
        <div className="mt-4 grid grid-cols-2 gap-3">
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="text-xs text-slate-500">Inference time</p>
            <p className="mt-1 font-bold text-slate-900">
              {formatMilliseconds(record.inference_time_ms)}
            </p>
          </div>
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="text-xs text-slate-500">Foreground pixels</p>
            <p className="mt-1 font-bold text-slate-900">
              {area?.pixels !== null && area?.pixels !== undefined
                ? area.pixels.toLocaleString("id-ID")
                : "Tidak tersedia"}
            </p>
          </div>
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="text-xs text-slate-500">Area percentage</p>
            <p className="mt-1 font-bold text-slate-900">
              {area?.percentage !== null && area?.percentage !== undefined
                ? `${formatNumber(area.percentage, 4)}%`
                : "Tidak tersedia"}
            </p>
          </div>
          <div className="rounded-xl bg-slate-50 p-3">
            <p className="text-xs text-slate-500">Result version</p>
            <p className="mt-1 font-bold text-slate-900">
              v{record.version}
            </p>
          </div>
        </div>
      ) : (
        <p className="mt-4 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
          {errorMessage ||
            "Hasil untuk model ini tidak tersedia pada inference job ini."}
        </p>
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
    role === "researcher" ||
    role === "examiner";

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
     PREDICTION HISTORY AND ACTIVE COMPARISON
  ------------------------------------------------------- */

  const [history, setHistory] = useState<SegmentationRecord[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [activeComparison, setActiveComparison] =
    useState<ActiveComparison | null>(null);

  /* -------------------------------------------------------
     INFERENCE SETTINGS AND JOB STATE
  ------------------------------------------------------- */

  const [confidence, setConfidence] = useState(() => {
    try {
      const value = Number(
        localStorage.getItem("bts_default_yolo_confidence"),
      );
      return Number.isFinite(value) && value >= 0.01 && value <= 1
        ? value
        : 0.25;
    } catch {
      return 0.25;
    }
  });

  const [loadingInference, setLoadingInference] = useState(false);
  const [jobProgress, setJobProgress] = useState(0);
  const [jobStage, setJobStage] = useState("");
  const [jobStatus, setJobStatus] = useState("");
  const [jobError, setJobError] = useState<string | null>(null);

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
    () => mriImages.find((image) => image.id === selectedMRI) ?? null,
    [mriImages, selectedMRI],
  );

  const selectedPatientRecord = useMemo(
    () => patients.find((patient) => patient.id === selectedPatient) ?? null,
    [patients, selectedPatient],
  );

  const selectedPatientLabel =
    selectedPatientRecord?.patient_code ||
    selectedPatientRecord?.subject_label ||
    selectedPatientRecord?.full_name ||
    selectedPatientRecord?.name ||
    selectedPatient;

  const comparisonPairs = useMemo(
    () => buildComparisonPairs(history),
    [history],
  );

  const unpairedPredictionRecords = useMemo(
    () => getUnpairedPredictionRecords(history, comparisonPairs),
    [history, comparisonPairs],
  );

  const isBusy =
    loadingPatients ||
    loadingMRI ||
    loadingPreview ||
    loadingHistory ||
    loadingInference ||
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
      setActiveComparison(null);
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
     LOAD SAVED SEGMENTATION HISTORY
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
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          "Gagal mengambil riwayat prediksi segmentasi.",
        ),
      );
    } finally {
      setLoadingHistory(false);
    }
  }, [selectedMRI]);

  useEffect(() => {
    setHistory([]);
    setActiveComparison(null);
    setJobProgress(0);
    setJobStage("");
    setJobStatus("");
    setJobError(null);

    if (selectedMRI) {
      void loadHistory();
    }
  }, [selectedMRI, loadHistory]);

  /* =======================================================
     OPEN A SAVED PAIRED COMPARISON
  ======================================================= */

  const openComparison = useCallback(
    async (pair: ComparisonPair) => {
      if (pair.imageId !== selectedMRI) {
        setError(
          "Perbandingan ini berasal dari MRI yang berbeda. Pilih MRI sumber terlebih dahulu.",
        );
        return;
      }

      if (!pair.attentionRecord || !pair.yoloRecord) {
        setError(
          "Perbandingan berpasangan tidak lengkap. Kedua model harus berasal dari inference job yang sama.",
        );
        return;
      }

      setLoadingDetail(true);
      setError(null);
      setMessage(null);

      try {
        const [attention, yolo] = await Promise.all([
          getSegmentationDetail(pair.attentionRecord.id),
          getSegmentationDetail(pair.yoloRecord.id),
        ]);

        const attentionJobId = getParameters(attention).inference_job_id;
        const yoloJobId = getParameters(yolo).inference_job_id;

        if (
          attention.image_id !== yolo.image_id ||
          attention.image_id !== selectedMRI ||
          attentionJobId !== pair.jobId ||
          yoloJobId !== pair.jobId
        ) {
          throw new Error(
            "Validasi pasangan gagal: kedua hasil tidak berasal dari MRI dan inference job yang sama.",
          );
        }

        setActiveComparison({
          jobId: pair.jobId,
          imageId: pair.imageId,
          status: "completed",
          errorMessage: null,
          createdAt: pair.createdAt,
          attention,
          yolo,
        });

        setJobStatus("completed");
        setJobProgress(100);
        setJobStage("Loaded saved comparison");
        setMessage(
          "Riwayat perbandingan berhasil dibuka. Kedua hasil berasal dari inference job yang sama.",
        );
      } catch (err) {
        setError(
          getErrorMessage(
            err,
            "Gagal membuka detail perbandingan.",
          ),
        );
      } finally {
        setLoadingDetail(false);
      }
    },
    [selectedMRI],
  );

  /* =======================================================
     OPEN AN UNPAIRED PREDICTION WITHOUT CLAIMING COMPARISON
  ======================================================= */

  const openSinglePrediction = useCallback(
    async (record: SegmentationRecord) => {
      if (record.image_id !== selectedMRI) {
        setError("Prediksi ini berasal dari MRI yang berbeda.");
        return;
      }

      const model = getModelKey(record);
      if (!model) {
        setError("Model pada prediction record tidak dikenali.");
        return;
      }

      setLoadingDetail(true);
      setError(null);
      setMessage(null);

      try {
        const detail = await getSegmentationDetail(record.id);

        if (detail.image_id !== selectedMRI) {
          throw new Error("Prediction detail tidak cocok dengan MRI yang dipilih.");
        }

        const jobId =
          getParameters(detail).inference_job_id;
        const displayJobId =
          typeof jobId === "string"
            ? jobId
            : `single-record-${detail.id}`;

        setActiveComparison({
          jobId: displayJobId,
          imageId: detail.image_id,
          status: "partial",
          errorMessage:
            "Ini adalah hasil prediksi tunggal. Hasil ini tidak dipasangkan dengan inference job model lain dan tidak boleh dianggap sebagai perbandingan berpasangan.",
          createdAt: detail.created_at,
          attention: model === "attention_unet" ? detail : null,
          yolo: model === "yolo11_seg" ? detail : null,
        });

        setMessage(
          "Prediction detail dibuka sebagai hasil tunggal, bukan sebagai paired comparison.",
        );
      } catch (err) {
        setError(
          getErrorMessage(err, "Gagal membuka detail prediction record."),
        );
      } finally {
        setLoadingDetail(false);
      }
    },
    [selectedMRI],
  );

  /* =======================================================
     RUN BOTH MODELS IN ONE INFERENCE JOB
  ======================================================= */

  async function handleRunBothModels() {
    if (!selectedMRI) {
      setError("Pilih MRI terlebih dahulu.");
      return;
    }

    if (!canRunInference) {
      setError(
        "Role akun ini tidak memiliki izin menjalankan inference.",
      );
      return;
    }

    setError(null);
    setMessage(null);
    setJobError(null);
    setJobProgress(0);
    setJobStage("Creating inference job");
    setJobStatus("queued");
    setLoadingInference(true);
    setActiveComparison(null);

    try {
      const job = await createInferenceJob({
        image_id: selectedMRI,
        requested_model: "both",
        confidence,
      });

      let current = job;

      for (let attempt = 0; attempt < 1800; attempt += 1) {
        setJobProgress(current.progress ?? 0);
        setJobStage(current.stage ?? "Processing");
        setJobStatus(current.status);

        if (
          current.status === "completed" ||
          current.status === "failed" ||
          current.status === "cancelled"
        ) {
          break;
        }

        await new Promise<void>((resolve) => {
          window.setTimeout(resolve, 1500);
        });

        current = await getInferenceJob(job.id);
      }

      if (
        current.status !== "completed" &&
        current.status !== "failed" &&
        current.status !== "cancelled"
      ) {
        const timeoutMessage =
          "Waktu tunggu polling habis. Inference job mungkin masih berjalan di worker; periksa kembali riwayat setelah beberapa saat.";
        setJobError(timeoutMessage);
        throw new Error(timeoutMessage);
      }

      const resultIds = current.result_ids ?? [];
      const details = resultIds.length > 0
        ? await Promise.all(
            resultIds.map((id) => getSegmentationDetail(id)),
          )
        : [];

      const belongsToJob = (
        detail: SegmentationDetail,
        model: ModelKey,
      ) =>
        detail.image_id === selectedMRI &&
        detail.model_name === model &&
        getParameters(detail).inference_job_id === job.id;

      const attention =
        details.find((detail) =>
          belongsToJob(detail, "attention_unet"),
        ) ?? null;

      const yolo =
        details.find((detail) =>
          belongsToJob(detail, "yolo11_seg"),
        ) ?? null;

      if (current.status !== "completed") {
        const reason =
          current.error_message ||
          `Inference job berakhir dengan status ${current.status}.`;

        setJobError(reason);

        if (attention || yolo) {
          setActiveComparison({
            jobId: job.id,
            imageId: selectedMRI,
            status: current.status,
            errorMessage: reason,
            createdAt: current.created_at,
            attention,
            yolo,
          });
        }

        throw new Error(reason);
      }

      if (!attention || !yolo) {
        const reason =
          "Worker menyelesaikan job tetapi pasangan hasil Attention U-Net dan YOLO11-Seg tidak lengkap.";

        setJobError(reason);

        setActiveComparison({
          jobId: job.id,
          imageId: selectedMRI,
          status: "incomplete",
          errorMessage: reason,
          createdAt: current.created_at,
          attention,
          yolo,
        });

        throw new Error(reason);
      }

      setActiveComparison({
        jobId: job.id,
        imageId: selectedMRI,
        status: "completed",
        errorMessage: null,
        createdAt: current.completed_at ?? current.created_at,
        attention,
        yolo,
      });

      setJobStatus("completed");
      setJobProgress(100);
      setJobStage("Both models completed");

      await loadHistory();

      setMessage(
        "Kedua model selesai dijalankan pada MRI yang sama. Hasil tersimpan sebagai satu pasangan inference job.",
      );
    } catch (err) {
      const messageText = getErrorMessage(
        err,
        "Gagal menjalankan perbandingan kedua model.",
      );

      setError(messageText);
      setJobError(messageText);
    } finally {
      setLoadingInference(false);
    }
  }

  /* =======================================================
     CONFIDENCE SETTING PERSISTENCE
  ======================================================= */

  useEffect(() => {
    try {
      localStorage.setItem(
        "bts_default_yolo_confidence",
        String(confidence),
      );
    } catch {
      // Preference persistence is optional; inference still works.
    }
  }, [confidence]);

  /* =======================================================
     ACTIVE COMPARISON METRICS
  ======================================================= */

  const attentionArea = getModelArea(
    activeComparison?.attention ?? null,
  );

  const yoloArea = getModelArea(
    activeComparison?.yolo ?? null,
  );

  const attentionTime =
    activeComparison?.attention?.inference_time_ms ?? null;

  const yoloTime =
    activeComparison?.yolo?.inference_time_ms ?? null;

  const timeDifference =
    attentionTime !== null && yoloTime !== null
      ? Math.abs(attentionTime - yoloTime)
      : null;

  const timeDifferencePercent =
    attentionTime !== null &&
    yoloTime !== null &&
    attentionTime > 0
      ? (Math.abs(attentionTime - yoloTime) / attentionTime) * 100
      : null;

  const fasterModel =
    attentionTime !== null && yoloTime !== null
      ? attentionTime === yoloTime
        ? "Waktu sama"
        : attentionTime < yoloTime
          ? "Attention U-Net"
          : "YOLO11-Seg"
      : "Tidak tersedia";

  const areaDifference =
    attentionArea?.percentage !== null &&
    attentionArea?.percentage !== undefined &&
    yoloArea?.percentage !== null &&
    yoloArea?.percentage !== undefined
      ? Math.abs(
          attentionArea.percentage - yoloArea.percentage,
        )
      : null;

  const yoloConfidence = getYOLOConfidenceSummary(
    activeComparison?.yolo ?? null,
  );

  const yoloInstances = getYOLOInstances(
    activeComparison?.yolo ?? null,
  );

  const yoloClassCounts = getYOLOClassCounts(
    activeComparison?.yolo ?? null,
  );

  const attentionLabelSchema =
    getParameters(activeComparison?.attention)
      .mask_label_schema === "binary_foreground"
      ? "binary_foreground"
      : "with_background";

  const yoloLabelSchema =
    getParameters(activeComparison?.yolo)
      .mask_label_schema === "binary_foreground"
      ? "binary_foreground"
      : "with_background";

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
            Model Comparison & Inference Analysis
          </h1>

          <p className="mt-2 max-w-4xl text-sm leading-6 text-slate-600">
            Bandingkan Attention U-Net dan YOLO11-Seg pada MRI yang sama.
            Halaman ini menggunakan hasil inference aktual dan tidak
            membutuhkan Ground Truth atau anotasi manual.
          </p>
        </header>

        {/* ROLE INFORMATION */}

        <section className="rounded-xl border border-blue-200 bg-blue-50 p-4">
          <p className="text-sm font-semibold text-blue-900">
            Role: {role || "Unknown"}
          </p>

          <p className="mt-1 text-sm text-blue-800">
            {canRunInference
              ? "Akun ini dapat menjalankan inference berpasangan dan membuka riwayat perbandingan."
              : "Akun ini hanya dapat melihat riwayat dan hasil perbandingan yang dapat diakses."}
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
                Pilih pasien dan satu MRI yang akan diproses oleh kedua model.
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
                <option value="">-- Pilih pasien --</option>

                {patients.map((patient) => (
                  <option key={patient.id} value={patient.id}>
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
                  {loadingMRI ? "Memuat MRI..." : "-- Pilih MRI --"}
                </option>

                {mriImages.map((image) => (
                  <option key={image.id} value={image.id}>
                    {getMRIName(image)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {selectedImage && (
            <div className="mt-4 grid gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-3">
              <div>
                <p className="text-xs text-slate-500">MRI file</p>
                <p className="mt-1 break-all font-semibold text-slate-800">
                  {getMRIName(selectedImage)}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Dimensions</p>
                <p className="mt-1 font-semibold text-slate-800">
                  {selectedImage.width && selectedImage.height
                    ? `${selectedImage.width} × ${selectedImage.height}`
                    : "Tidak tersedia"}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Saved segmentation records</p>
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
            <div>
              <h2 className="font-semibold text-slate-900">
                Run paired model comparison
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Backend membuat satu inference job dengan requested_model
                <code className="mx-1 rounded bg-slate-100 px-1.5 py-0.5">
                  both
                </code>
                sehingga kedua hasil diikat ke MRI dan job yang sama.
              </p>
            </div>

            <div className="mt-5">
              <div className="mb-2 flex items-center justify-between">
                <label className="text-sm font-medium text-slate-700">
                  YOLO11-Seg confidence threshold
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
                Parameter threshold inference YOLO. Nilai ini bukan confidence
                hasil deteksi; confidence aktual ditampilkan dari setiap instance.
              </p>
            </div>

            <button
              type="button"
              onClick={() => void handleRunBothModels()}
              disabled={isBusy}
              className="mt-5 w-full rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loadingInference
                ? "Menjalankan Attention U-Net + YOLO11-Seg..."
                : "Run Attention U-Net + YOLO11-Seg"}
            </button>

            {(loadingInference || jobStatus) && (
              <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-slate-800">
                    Inference job status
                  </p>
                  <span className="text-xs font-bold uppercase text-blue-700">
                    {jobStatus || "Waiting"}
                  </span>
                </div>

                <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-blue-600 transition-all"
                    style={{
                      width: `${Math.max(0, Math.min(100, jobProgress))}%`,
                    }}
                  />
                </div>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                  <span>{jobStage || "Menunggu worker..."}</span>
                  <span>{jobProgress}%</span>
                </div>

                {jobError && (
                  <p className="mt-3 text-sm text-red-700">
                    {jobError}
                  </p>
                )}
              </div>
            )}
          </section>
        )}

        {/* READ-ONLY ROLE NOTICE */}

        {selectedMRI && !canRunInference && (
          <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
            Role akun ini tidak memiliki izin menjalankan inference.
            Kamu tetap dapat membuka perbandingan berpasangan yang sudah tersimpan.
          </section>
        )}

        {/* ACTIVE COMPARISON */}

        {activeComparison && (
          <section className="space-y-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-xl font-bold text-slate-900">
                  {activeComparison.attention && activeComparison.yolo
                    ? "Paired Comparison Results"
                    : "Single / Partial Prediction Review"}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Job ID: <span className="font-mono">{activeComparison.jobId}</span>
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Created: {formatDate(activeComparison.createdAt)}
                </p>
              </div>

              <StatusPill
                status={
                  activeComparison.attention && activeComparison.yolo
                    ? "success"
                    : activeComparison.attention || activeComparison.yolo
                      ? "warning"
                      : "danger"
                }
              />
            </div>

            {activeComparison.errorMessage && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
                {activeComparison.errorMessage}
              </div>
            )}

            {/* MODEL STATUS CARDS */}

            <div className="grid gap-4 lg:grid-cols-2">
              <ModelStatusCard
                model="attention_unet"
                record={activeComparison.attention}
                missingStatus={
                  activeComparison.status === "failed"
                    ? "danger"
                    : "warning"
                }
                errorMessage={
                  activeComparison.attention
                    ? null
                    : `Attention U-Net tidak menghasilkan record pada job ini. ${activeComparison.errorMessage ?? ""}`
                }
              />

              <ModelStatusCard
                model="yolo11_seg"
                record={activeComparison.yolo}
                missingStatus={
                  activeComparison.status === "failed"
                    ? "danger"
                    : "warning"
                }
                errorMessage={
                  activeComparison.yolo
                    ? null
                    : `YOLO11-Seg tidak menghasilkan record pada job ini. ${activeComparison.errorMessage ?? ""}`
                }
              />
            </div>

            {/* SIDE-BY-SIDE SEGMENTATION */}

            <section className="space-y-4">
              <div>
                <h3 className="text-lg font-bold text-slate-900">
                  Side-by-side segmentation
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  Kedua viewer menggunakan preview MRI yang sama dan mask
                  dari record hasil inference job ini.
                </p>
              </div>

              <div className="grid items-start gap-5 xl:grid-cols-2">
                {activeComparison.attention ? (
                  <SegmentationViewer
                    title="Attention U-Net · Binary foreground"
                    imageUrl={previewUrl}
                    maskBase64={
                      activeComparison.attention.mask_png_base64
                    }
                    loading={loadingPreview}
                    labelSchema={attentionLabelSchema}
                  />
                ) : (
                  <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                    Attention U-Net mask tidak tersedia.
                  </div>
                )}

                {activeComparison.yolo ? (
                  <SegmentationViewer
                    title="YOLO11-Seg · Semantic classes"
                    imageUrl={previewUrl}
                    maskBase64={
                      activeComparison.yolo.mask_png_base64
                    }
                    loading={loadingPreview}
                    labelSchema={yoloLabelSchema}
                  />
                ) : (
                  <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                    YOLO11-Seg mask tidak tersedia.
                  </div>
                )}
              </div>
            </section>

            {/* DESCRIPTIVE COMPARISON */}

            <section className="space-y-4">
              <div>
                <h3 className="text-lg font-bold text-slate-900">
                  Inference and mask comparison
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  Ringkasan deskriptif dari output model, bukan metrik akurasi
                  terhadap Ground Truth.
                </p>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <SummaryCard
                  label="Attention inference"
                  value={formatMilliseconds(attentionTime)}
                  detail="Waktu yang disimpan backend"
                />
                <SummaryCard
                  label="YOLO inference"
                  value={formatMilliseconds(yoloTime)}
                  detail="Waktu yang disimpan backend"
                />
                <SummaryCard
                  label="Time difference"
                  value={formatMilliseconds(timeDifference)}
                  detail={`Lebih cepat: ${fasterModel}`}
                />
                <SummaryCard
                  label="Time difference (%)"
                  value={
                    timeDifferencePercent === null
                      ? "Tidak tersedia"
                      : `${formatNumber(timeDifferencePercent, 2)}%`
                  }
                  detail="Relatif terhadap waktu Attention U-Net"
                />
                <SummaryCard
                  label="Area percentage gap"
                  value={
                    areaDifference === null
                      ? "Tidak tersedia"
                      : `${formatNumber(areaDifference, 4)}%`
                  }
                  detail="Selisih absolut persentase foreground"
                />
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className="rounded-2xl border border-slate-200 bg-white p-5">
                  <h4 className="font-semibold text-slate-900">
                    Segmentation area
                  </h4>

                  <div className="mt-4 space-y-4">
                    <div>
                      <div className="mb-1 flex justify-between gap-3 text-sm">
                        <span className="text-slate-600">Attention U-Net</span>
                        <strong className="tabular-nums">
                          {attentionArea?.percentage !== null &&
                          attentionArea?.percentage !== undefined
                            ? `${formatNumber(attentionArea.percentage, 4)}%`
                            : "Tidak tersedia"}
                        </strong>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-rose-500"
                          style={{
                            width: `${Math.max(0, Math.min(100, attentionArea?.percentage ?? 0))}%`,
                          }}
                        />
                      </div>
                    </div>

                    <div>
                      <div className="mb-1 flex justify-between gap-3 text-sm">
                        <span className="text-slate-600">YOLO11-Seg</span>
                        <strong className="tabular-nums">
                          {yoloArea?.percentage !== null &&
                          yoloArea?.percentage !== undefined
                            ? `${formatNumber(yoloArea.percentage, 4)}%`
                            : "Tidak tersedia"}
                        </strong>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-blue-500"
                          style={{
                            width: `${Math.max(0, Math.min(100, yoloArea?.percentage ?? 0))}%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>

                  <p className="mt-4 text-xs leading-5 text-slate-500">
                    Area dihitung dari pixel_count kelas foreground pada
                    metadata hasil segmentasi. Satuan yang ditampilkan adalah
                    piksel dan persentase citra, bukan luas fisik jaringan.
                  </p>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-5">
                  <h4 className="font-semibold text-slate-900">
                    Inference time
                  </h4>

                  <div className="mt-4 space-y-4">
                    <div>
                      <div className="mb-1 flex justify-between gap-3 text-sm">
                        <span className="text-slate-600">Attention U-Net</span>
                        <strong>{formatMilliseconds(attentionTime)}</strong>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-rose-500"
                          style={{
                            width: `${
                              attentionTime !== null && yoloTime !== null
                                ? Math.max(
                                    0,
                                    Math.min(
                                      100,
                                      (attentionTime /
                                        Math.max(attentionTime, yoloTime, 1)) *
                                        100,
                                    ),
                                  )
                                : 0
                            }%`,
                          }}
                        />
                      </div>
                    </div>

                    <div>
                      <div className="mb-1 flex justify-between gap-3 text-sm">
                        <span className="text-slate-600">YOLO11-Seg</span>
                        <strong>{formatMilliseconds(yoloTime)}</strong>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-blue-500"
                          style={{
                            width: `${
                              attentionTime !== null && yoloTime !== null
                                ? Math.max(
                                    0,
                                    Math.min(
                                      100,
                                      (yoloTime /
                                        Math.max(attentionTime, yoloTime, 1)) *
                                        100,
                                    ),
                                  )
                                : 0
                            }%`,
                          }}
                        />
                      </div>
                    </div>
                  </div>

                  <p className="mt-4 text-xs leading-5 text-slate-500">
                    Waktu berasal dari inference_time_ms yang disimpan oleh
                    worker untuk masing-masing record. Nilai ini tidak
                    termasuk estimasi waktu dari frontend.
                  </p>
                </div>
              </div>
            </section>

            {/* CLASSIFICATION AND CONFIDENCE */}

            <section className="grid gap-4 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <h3 className="font-semibold text-slate-900">
                  Attention U-Net · Class information
                </h3>

                <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm leading-6 text-amber-900">
                  Attention U-Net pada pipeline ini menyimpan mask
                  <strong> binary foreground/background</strong>. Model ini
                  tidak menghasilkan prediksi kelas Glioma, Meningioma, atau
                  Pituitary secara independen. Klasifikasi untuk model ini
                  ditampilkan sebagai tidak tersedia, bukan dibuat dari mask.
                </div>

                <div className="mt-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Mask label schema
                  </p>
                  <p className="mt-1 font-semibold text-slate-800">
                    {activeComparison.attention
                      ? String(
                          getParameters(activeComparison.attention)
                            .mask_label_schema ?? "Tidak tersedia",
                        )
                      : "Tidak tersedia"}
                  </p>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <h3 className="font-semibold text-slate-900">
                  YOLO11-Seg · Classification and confidence
                </h3>

                {!activeComparison.yolo ? (
                  <p className="mt-3 text-sm text-slate-500">
                    Hasil YOLO11-Seg tidak tersedia.
                  </p>
                ) : yoloInstances.length === 0 ? (
                  <p className="mt-3 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
                    Tidak ada instance yang tersimpan pada hasil inference ini.
                    Confidence deteksi tidak tersedia.
                  </p>
                ) : (
                  <>
                    <div className="mt-3 grid grid-cols-3 gap-2">
                      <div className="rounded-xl bg-slate-50 p-3">
                        <p className="text-xs text-slate-500">Instances</p>
                        <p className="mt-1 text-lg font-bold text-slate-900">
                          {yoloConfidence.count}
                        </p>
                      </div>
                      <div className="rounded-xl bg-slate-50 p-3">
                        <p className="text-xs text-slate-500">Highest</p>
                        <p className="mt-1 text-lg font-bold text-slate-900">
                          {yoloConfidence.highest === null
                            ? "N/A"
                            : formatNumber(yoloConfidence.highest, 4)}
                        </p>
                      </div>
                      <div className="rounded-xl bg-slate-50 p-3">
                        <p className="text-xs text-slate-500">Average</p>
                        <p className="mt-1 text-lg font-bold text-slate-900">
                          {yoloConfidence.average === null
                            ? "N/A"
                            : formatNumber(yoloConfidence.average, 4)}
                        </p>
                      </div>
                    </div>

                    <div className="mt-4 overflow-x-auto">
                      <table className="w-full min-w-[420px] text-left text-sm">
                        <thead>
                          <tr className="border-b border-slate-200 text-xs text-slate-500">
                            <th className="px-2 py-2">Instance</th>
                            <th className="px-2 py-2">Class</th>
                            <th className="px-2 py-2">Confidence</th>
                            <th className="px-2 py-2">Pixels</th>
                          </tr>
                        </thead>
                        <tbody>
                          {yoloInstances.map((instance, index) => (
                            <tr
                              key={instance.instance_id ?? index}
                              className="border-b border-slate-100 last:border-0"
                            >
                              <td className="px-2 py-2">
                                {instance.instance_id ?? index + 1}
                              </td>
                              <td className="px-2 py-2 font-medium">
                                {getDetectionClassLabel(instance)}
                              </td>
                              <td className="px-2 py-2 tabular-nums">
                                {typeof instance.confidence === "number"
                                  ? formatNumber(instance.confidence, 4)
                                  : "Tidak tersedia"}
                              </td>
                              <td className="px-2 py-2 tabular-nums">
                                {typeof instance.pixel_count === "number"
                                  ? instance.pixel_count.toLocaleString("id-ID")
                                  : "Tidak tersedia"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}

                <div className="mt-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Detection count by class
                  </p>

                  {yoloClassCounts.length === 0 ? (
                    <p className="mt-1 text-sm text-slate-500">
                      Tidak ada data deteksi per kelas.
                    </p>
                  ) : (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {yoloClassCounts.map((item) => (
                        <span
                          key={item.name}
                          className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800"
                        >
                          {item.name}: {item.count}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </section>

            {/* SUMMARY TABLE */}

            <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <div className="border-b border-slate-200 p-5">
                <h3 className="font-semibold text-slate-900">
                  Prediction summary
                </h3>
                <p className="mt-1 text-sm text-slate-500">
                  Ringkasan data aktual dari kedua segmentation record.
                </p>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Model</th>
                      <th className="px-4 py-3">Inference status</th>
                      <th className="px-4 py-3">Class prediction</th>
                      <th className="px-4 py-3">Detections</th>
                      <th className="px-4 py-3">Max confidence</th>
                      <th className="px-4 py-3">Area</th>
                      <th className="px-4 py-3">Time</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="border-t border-slate-100">
                      <td className="px-4 py-3 font-semibold">
                        Attention U-Net
                      </td>
                      <td className="px-4 py-3">
                        {activeComparison.attention ? "Completed" : "Unavailable"}
                      </td>
                      <td className="px-4 py-3">
                        Binary foreground only
                      </td>
                      <td className="px-4 py-3">N/A</td>
                      <td className="px-4 py-3">N/A</td>
                      <td className="px-4 py-3">
                        {attentionArea?.pixels !== null &&
                        attentionArea?.pixels !== undefined
                          ? `${attentionArea.pixels.toLocaleString("id-ID")} px`
                          : "N/A"}
                      </td>
                      <td className="px-4 py-3">
                        {formatMilliseconds(attentionTime)}
                      </td>
                    </tr>
                    <tr className="border-t border-slate-100">
                      <td className="px-4 py-3 font-semibold">
                        YOLO11-Seg
                      </td>
                      <td className="px-4 py-3">
                        {activeComparison.yolo ? "Completed" : "Unavailable"}
                      </td>
                      <td className="px-4 py-3">
                        {yoloClassCounts.length > 0
                          ? yoloClassCounts.map((item) => item.name).join(", ")
                          : "Tidak ada kelas terdeteksi"}
                      </td>
                      <td className="px-4 py-3">
                        {activeComparison.yolo
                          ? yoloConfidence.count
                          : "N/A"}
                      </td>
                      <td className="px-4 py-3">
                        {yoloConfidence.highest === null
                          ? "N/A"
                          : formatNumber(yoloConfidence.highest, 4)}
                      </td>
                      <td className="px-4 py-3">
                        {yoloArea?.pixels !== null &&
                        yoloArea?.pixels !== undefined
                          ? `${yoloArea.pixels.toLocaleString("id-ID")} px`
                          : "N/A"}
                      </td>
                      <td className="px-4 py-3">
                        {formatMilliseconds(yoloTime)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            {/* CLASS LEGEND */}

            <section className="rounded-2xl border border-slate-200 bg-white p-5">
              <h3 className="font-semibold text-slate-900">
                Semantic class mapping
              </h3>

              <p className="mt-1 text-xs leading-5 text-slate-500">
                Pemetaan kelas yang digunakan oleh semantic mask YOLO11-Seg.
                Attention U-Net pada konfigurasi saat ini tetap binary foreground.
              </p>

              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  { id: 0, name: "Background", color: "bg-slate-400" },
                  { id: 1, name: "Glioma", color: "bg-red-500" },
                  { id: 2, name: "Meningioma", color: "bg-blue-500" },
                  { id: 3, name: "Pituitary", color: "bg-green-500" },
                ].map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center gap-3 rounded-xl bg-slate-50 p-3"
                  >
                    <span className={`h-4 w-4 rounded ${item.color}`} />
                    <div>
                      <p className="text-sm font-semibold text-slate-800">
                        {item.name}
                      </p>
                      <p className="text-xs text-slate-500">
                        Application class ID {item.id}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </section>
        )}

        {/* PREDICTION HISTORY */}

        {selectedMRI && (
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-5">
              <div>
                <h2 className="font-semibold text-slate-900">
                  Paired Prediction History
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  Hanya menampilkan pasangan Attention U-Net + YOLO11-Seg
                  yang memiliki inference_job_id sama dan berasal dari MRI ini.
                </p>
              </div>

              <button
                type="button"
                onClick={() => void loadHistory()}
                disabled={loadingHistory}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {loadingHistory ? "Memuat..." : "Refresh history"}
              </button>
            </div>

            {comparisonPairs.length === 0 ? (
              <div className="p-8 text-center">
                <p className="font-semibold text-slate-800">
                  Belum ada perbandingan berpasangan.
                </p>
                <p className="mt-2 text-sm text-slate-500">
                  Jalankan kedua model menggunakan tombol Run paired model
                  comparison. Prediksi tunggal atau record tanpa job ID yang
                  sama tidak akan digabungkan sebagai satu perbandingan.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1100px] text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Date / time</th>
                      <th className="px-4 py-3">Patient / MRI</th>
                      <th className="px-4 py-3">Inference job</th>
                      <th className="px-4 py-3">Attention time</th>
                      <th className="px-4 py-3">YOLO time</th>
                      <th className="px-4 py-3">YOLO classes / confidence</th>
                      <th className="px-4 py-3">Pair status</th>
                      <th className="px-4 py-3">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisonPairs.map((pair) => (
                      <tr
                        key={pair.jobId}
                        className="border-t border-slate-100"
                      >
                        <td className="whitespace-nowrap px-4 py-3">
                          {formatDate(pair.createdAt)}
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-semibold text-slate-800">
                            {selectedPatientLabel || "Patient"}
                          </p>
                          <p className="mt-1 max-w-[220px] truncate text-xs text-slate-500">
                            {selectedImage ? getMRIName(selectedImage) : pair.imageId}
                          </p>
                        </td>
                        <td className="px-4 py-3 font-mono text-xs">
                          {pair.jobId.slice(0, 12)}…
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {formatMilliseconds(pair.attentionRecord?.inference_time_ms)}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {formatMilliseconds(pair.yoloRecord?.inference_time_ms)}
                        </td>
                        <td className="px-4 py-3">
                          <p className="max-w-[240px] text-xs text-slate-700">
                            {getYOLOClassCounts(pair.yoloRecord)
                              .map((item) => `${item.name} (${item.count})`)
                              .join(", ") || "Tidak ada deteksi"}
                          </p>
                          <p className="mt-1 text-xs text-slate-500">
                            Max confidence: {
                              getYOLOConfidenceSummary(pair.yoloRecord).highest === null
                                ? "Tidak tersedia"
                                : formatNumber(
                                    getYOLOConfidenceSummary(pair.yoloRecord).highest,
                                    4,
                                  )
                            }
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <StatusPill status="success"/>
                        </td>
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => void openComparison(pair)}
                            disabled={loadingDetail || isBusy}
                            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-700 disabled:opacity-50"
                          >
                            {loadingDetail
                              ? "Opening..."
                              : "View comparison"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {/* UNPAIRED PREDICTION HISTORY */}

        {selectedMRI && unpairedPredictionRecords.length > 0 && (
          <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 p-5">
              <h2 className="font-semibold text-slate-900">
                Other Prediction History · Not Paired
              </h2>
              <p className="mt-1 text-sm text-slate-500">
                Hasil tunggal tetap tersedia untuk ditinjau, tetapi tidak
                digabungkan dengan hasil dari job lain sebagai perbandingan.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Date / time</th>
                    <th className="px-4 py-3">Model</th>
                    <th className="px-4 py-3">Class / detections</th>
                    <th className="px-4 py-3">Inference time</th>
                    <th className="px-4 py-3">Pair status</th>
                    <th className="px-4 py-3">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {unpairedPredictionRecords.map((record) => (
                    <tr
                      key={record.id}
                      className="border-t border-slate-100"
                    >
                      <td className="whitespace-nowrap px-4 py-3">
                        {formatDate(record.created_at)}
                      </td>
                      <td className="px-4 py-3 font-semibold">
                        {MODEL_LABELS[
                          getModelKey(record) ?? "attention_unet"
                        ]}
                      </td>
                      <td className="px-4 py-3">
                        {getModelKey(record) === "yolo11_seg"
                          ? getYOLOClassCounts(record)
                              .map((item) => `${item.name} (${item.count})`)
                              .join(", ") || "Tidak ada deteksi"
                          : "Binary foreground"}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {formatMilliseconds(record.inference_time_ms)}
                      </td>
                      <td className="px-4 py-3">
                        <StatusPill status="warning"/>
                      </td>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => void openSinglePrediction(record)}
                          disabled={loadingDetail || isBusy}
                          className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          View single result
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* NO MRI SELECTED */}

        {!selectedMRI && (
          <section className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
            <h2 className="font-semibold text-slate-800">
              Select a patient and MRI to begin
            </h2>
            <p className="mt-2 text-sm text-slate-500">
              Setelah MRI dipilih, kamu dapat melihat preview, menjalankan
              kedua model, membandingkan hasil segmentasi, dan membuka riwayat
              inference berpasangan.
            </p>
          </section>
        )}

      </div>
    </main>
  );
}
