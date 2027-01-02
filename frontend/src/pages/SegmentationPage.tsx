import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { useAuth } from "../context/AuthContext";

import SegmentationViewer from "../components/segmentation/SegmentationViewer";
import SegmentationEditor from "../components/segmentation/SegmentationEditor";
import ModelResultCard from "../components/segmentation/ModelResultCard";

import {
  getPatients,
  getPatientMRI,
  getMRIImageBlob,
  createInferenceJob,
  getInferenceJob,
  saveSegmentationResult,
  updateSegmentationResult,
  getSegmentationHistory,
  getSegmentationDetail,
  getDatasetProvenanceOptions,
  getAIModelStatus,
} from "../services/segmentationApi";

import type {
  DatasetProvenanceOption,
  AIModelStatus,
  InferenceProvider,
} from "../services/segmentationApi";

import type {
  PatientSummary,
  MRIImage,
  InferenceResult,
  ClassStatistic,
} from "../types/segmentation";

import {
  TUMOR_CLASSES,
} from "../types/segmentation";

import type {
  SegmentationRecord,
  SegmentationDetail,
  SegmentationSavePayload,
  SegmentationUpdatePayload,
} from "../types/segmentationStorage";

/* =========================================================
   HELPERS
========================================================= */

/**
 * Hilangkan MRI duplikat berdasarkan primary key backend.
 * API dapat mengembalikan record yang sama lebih dari sekali; UI harus
 * menampilkan satu pilihan per MRI dan tidak boleh memilih record tanpa ID.
 */
function uniqueMRIImagesById(images: MRIImage[]): MRIImage[] {
  const seen = new Set<string>();
  const unique: MRIImage[] = [];

  for (const image of images) {
    const id = typeof image?.id === "string" ? image.id.trim() : "";
    if (!id || seen.has(id)) continue;
    seen.add(id);
    unique.push(image);
  }

  return unique;
}

function extractMask(
  result: InferenceResult | null,
): string | null {
  if (!result) return null;

  if (
    result.mask &&
    typeof result.mask.data === "string" &&
    result.mask.data.length > 0
  ) {
    return result.mask.data;
  }

  const candidates = [
    result.semantic_mask_png_base64,
    result.semantic_mask_base64,
    result.mask_png_base64,
    result.mask_base64,
  ];

  return (
    candidates.find(
      (value): value is string =>
        typeof value === "string" && value.length > 0,
    ) ?? null
  );
}

function extractStoredMask(
  detail: SegmentationDetail,
): string | null {
  const maskBase64 = detail.mask_png_base64;

  if (
    typeof maskBase64 !== "string" ||
    maskBase64.trim().length === 0
  ) {
    return null;
  }

  return maskBase64;
}

function getMRIName(mri: MRIImage): string {
  return (
    mri.original_filename ||
    mri.filename ||
    mri.stored_filename ||
    mri.file_name ||
    `MRI ${mri.id.slice(0, 8)}`
  );
}

function formatFileSize(size?: number): string {
  if (
    typeof size !== "number" ||
    !Number.isFinite(size) ||
    size <= 0
  ) {
    return "-";
  }

  return `${(size / 1024 / 1024).toFixed(2)} MB`;
}

function formatDate(value?: string): string {
  if (!value) return "-";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleString("id-ID");
}

function getErrorMessage(
  error: unknown,
  fallback: string,
): string {
  if (
    typeof error === "object" &&
    error !== null &&
    "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: unknown;
            message?: unknown;
          };
        };
      }
    ).response;

    const detail = response?.data?.detail ?? response?.data?.message;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail)) {
      return detail
        .map((item) =>
          typeof item === "object" && item !== null && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : String(item),
        )
        .join("; ");
    }
  }

  if (error instanceof Error && error.message) {
    return error.message;
  }

  return fallback;
}

function getRoleDescription(role: string): string {
  switch (role) {
    case "admin":
      return "Admin dapat mengelola seluruh data, menjalankan inference, dan melakukan anotasi.";

    case "researcher":
      return "Researcher dapat mengelola data miliknya, menjalankan inference, dan melakukan anotasi.";

    case "examiner":
      return "Examiner dapat mengelola workspace miliknya, menjalankan inference, dan melakukan anotasi.";

    case "annotator":
      return "Annotator dapat melihat data yang ditugaskan dan membuat atau mengedit anotasi.";

    case "viewer":
      return "Viewer hanya dapat melihat data dan hasil segmentasi yang ditugaskan.";

    default:
      return "Hak akses akun belum dapat dikenali.";
  }
}

/**
 * Normalisasi `class_statistics` dari backend menjadi array
 * `ClassStatistic[]` sesuai kontrak `InferenceResult`.
 *
 * Backend bisa mengirim dalam beberapa bentuk:
 *  - Array langsung: [{ class_id, class_name, pixel_count, ... }]
 *  - Objek dengan array di `per_class`, `class_statistics`, atau `classes`
 *  - Objek tunggal dengan field class_id/class_name/pixel_count
 */
function normalizeClassStatistics(
  raw: unknown,
): ClassStatistic[] {
  if (Array.isArray(raw)) {
    return raw
      .filter(
        (item): item is Record<string, unknown> =>
          typeof item === "object" && item !== null,
      )
      .map(coerceClassStatistic);
  }

  if (typeof raw === "object" && raw !== null) {
    const obj = raw as Record<string, unknown>;

    for (const key of ["per_class", "class_statistics", "classes", "stats"]) {
      const candidate = obj[key];
      if (Array.isArray(candidate)) {
        return candidate
          .filter(
            (item): item is Record<string, unknown> =>
              typeof item === "object" && item !== null,
          )
          .map(coerceClassStatistic);
      }
    }

    // Objek tunggal yang tampak seperti satu ClassStatistic.
    if (
      "class_id" in obj ||
      "class_name" in obj ||
      "pixel_count" in obj
    ) {
      return [coerceClassStatistic(obj)];
    }
  }

  return [];
}

function coerceClassStatistic(
  item: Record<string, unknown>,
): ClassStatistic {
  const classId = Number(
    item.class_id ?? item.id ?? item.label ?? 0,
  );

  const className = String(
    item.class_name ??
      item.name ??
      item.label_name ??
      `Class ${Number.isFinite(classId) ? classId : "?"}`,
  );

  const pixelCount = Number(
    item.pixel_count ?? item.pixels ?? item.area ?? 0,
  );

  const percentage = Number(
    item.percentage ?? item.percent ?? item.ratio ?? 0,
  );

  return {
    ...(item as Partial<ClassStatistic>),
    class_id: Number.isFinite(classId) ? classId : 0,
    class_name: className,
    pixel_count: Number.isFinite(pixelCount) ? pixelCount : 0,
    percentage: Number.isFinite(percentage) ? percentage : 0,
  } as ClassStatistic;
}

/* =========================================================
   MAIN PAGE
========================================================= */


async function thresholdProbabilityPng(base64: string, threshold: number, targetWidth: number, targetHeight: number): Promise<{ data: string; hasForeground: boolean }> {
  const image = new Image();
  image.src = `data:image/png;base64,${base64}`;
  await new Promise<void>((resolve, reject) => {
    image.onload = () => resolve();
    image.onerror = () => reject(new Error("Probability map tidak dapat dibaca browser."));
  });
  const canvas = document.createElement("canvas");
  canvas.width = targetWidth || image.naturalWidth;
  canvas.height = targetHeight || image.naturalHeight;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Canvas 2D tidak tersedia untuk threshold mask.");
  context.imageSmoothingEnabled = true;
  context.imageSmoothingQuality = "high";
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
  let hasForeground = false;
  for (let i = 0; i < pixels.data.length; i += 4) {
    const foreground = pixels.data[i] / 255 > threshold;
    const value = foreground ? 255 : 0;
    if (foreground) hasForeground = true;
    pixels.data[i] = value;
    pixels.data[i + 1] = value;
    pixels.data[i + 2] = value;
    pixels.data[i + 3] = 255;
  }
  context.putImageData(pixels, 0, 0);
  return { data: canvas.toDataURL("image/png").split(",")[1], hasForeground };
}

export default function SegmentationPage() {
  const { user } = useAuth();

  /* -------------------------------------------------------
     ROLE PERMISSIONS
  ------------------------------------------------------- */

  const role = user?.role ?? "";

  const canRunInference =
    role === "admin" || role === "researcher" || role === "examiner";

  const canAnnotate =
    role === "admin" ||
    role === "researcher" || role === "examiner" ||
    role === "annotator";

  /* -------------------------------------------------------
     PATIENT STATE
  ------------------------------------------------------- */

  const [patients, setPatients] =
    useState<PatientSummary[]>([]);

  const [selectedPatient, setSelectedPatient] =
    useState("");

  const [loadingPatients, setLoadingPatients] =
    useState(false);

  /* -------------------------------------------------------
     MRI STATE
  ------------------------------------------------------- */

  const [mriImages, setMriImages] =
    useState<MRIImage[]>([]);

  const [selectedMRI, setSelectedMRI] =
    useState("");

  const [loadingMRI, setLoadingMRI] =
    useState(false);

  const [previewUrl, setPreviewUrl] =
    useState<string | null>(null);

  const [loadingPreview, setLoadingPreview] =
    useState(false);

  /* -------------------------------------------------------
     REQUEST REFERENCES

     Mencegah respons API lama memperbarui state MRI baru.
  ------------------------------------------------------- */

  const selectedMRIRef = useRef(selectedMRI);
  selectedMRIRef.current = selectedMRI;

  const historyRequestRef = useRef(0);
  const detailRequestRef = useRef(0);

  /* -------------------------------------------------------
     DATASET PROVENANCE STATE
  ------------------------------------------------------- */

  const [provenanceOptions, setProvenanceOptions] =
    useState<DatasetProvenanceOption[]>([]);

  const [selectedProvenanceId, setSelectedProvenanceId] =
    useState("");

  const [loadingProvenanceOptions, setLoadingProvenanceOptions] =
    useState(false);

  const [provenanceError, setProvenanceError] =
    useState<string | null>(null);

  /* -------------------------------------------------------
     INFERENCE STATE
  ------------------------------------------------------- */

  const [attentionResult, setAttentionResult] =
    useState<InferenceResult | null>(null);

  const [yoloResult, setYoloResult] =
    useState<InferenceResult | null>(null);

  const [ensembleResult, setEnsembleResult] =
    useState<InferenceResult | null>(null);

  const [automaticAttentionThreshold, setAutomaticAttentionThreshold] = useState(true);

  const [attentionThreshold, setAttentionThreshold] = useState(() => {
    try {
      const value = Number(localStorage.getItem("bts_attention_foreground_threshold_v3"));
      return Number.isFinite(value) && value >= 0.01 && value <= 1
        ? value
        : 0.03;
    } catch {
      return 0.03;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem("bts_attention_foreground_threshold_v3", String(attentionThreshold));
    } catch {
      // Preferensi lokal opsional.
    }
  }, [attentionThreshold]);

  const [confidence, setConfidence] = useState(() => {
    try {
      const value = Number(localStorage.getItem("bts_default_yolo_confidence"));
      return Number.isFinite(value) && value >= 0.01 && value <= 1
        ? value
        : 0.25;
    } catch {
      return 0.25;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem("bts_default_yolo_confidence", String(confidence));
    } catch {
      // Penyimpanan preferensi bersifat opsional; inference tetap berjalan.
    }
  }, [confidence]);

  const [inferenceProvider, setInferenceProvider] =
    useState<InferenceProvider>("codespaces");

  const [loadingAttention, setLoadingAttention] =
    useState(false);

  const [loadingYOLO, setLoadingYOLO] =
    useState(false);

  const [loadingCompare, setLoadingCompare] =
    useState(false);

  const [savingAnnotation, setSavingAnnotation] =
    useState(false);

  /* -------------------------------------------------------
     HISTORY STATE
  ------------------------------------------------------- */

  const [history, setHistory] =
    useState<SegmentationRecord[]>([]);

  const [selectedHistoryId, setSelectedHistoryId] =
    useState("");

  const [loadingHistory, setLoadingHistory] =
    useState(false);

  const [loadingHistoryDetail, setLoadingHistoryDetail] =
    useState(false);

  const [storedMask, setStoredMask] =
    useState<string | null>(null);

  const [storedDetail, setStoredDetail] =
    useState<SegmentationDetail | null>(null);

  /* -------------------------------------------------------
     EDITOR STATE
  ------------------------------------------------------- */

  const [editorOpen, setEditorOpen] = useState(false);

  const [editorInitialMask, setEditorInitialMask] =
    useState<string | null>(null);

  const [editorMaskSchema, setEditorMaskSchema] =
    useState<"semantic" | "binary_foreground">("semantic");

  const [editorTitle, setEditorTitle] =
    useState("Manual Segmentation Annotation");

  const [editingRecordId, setEditingRecordId] =
    useState<string | null>(null);

  /*
   * ID MRI dikunci ketika editor dibuka.
   * Penyimpanan anotasi tidak bergantung pada pilihan MRI
   * yang mungkin berubah setelah editor dibuka.
   */
  const [editorImageId, setEditorImageId] =
    useState<string | null>(null);

  /* -------------------------------------------------------
     GENERAL STATE
  ------------------------------------------------------- */

  const [error, setError] =
    useState<string | null>(null);

  const [message, setMessage] =
    useState<string | null>(null);

  /* -------------------------------------------------------
     AI MODEL AVAILABILITY
  ------------------------------------------------------- */

  const [modelStatus, setModelStatus] =
    useState<AIModelStatus | null>(null);

  const [loadingModelStatus, setLoadingModelStatus] =
    useState(false);

  const [modelStatusError, setModelStatusError] =
    useState<string | null>(null);

  const [inferenceProgress, setInferenceProgress] = useState(0);
  const [inferenceStage, setInferenceStage] = useState("");

  /* -------------------------------------------------------
     DERIVED STATE
  ------------------------------------------------------- */

  const selectedPatientData = useMemo(
    () =>
      patients.find(
        (patient) => patient.id === selectedPatient,
      ) ?? null,
    [patients, selectedPatient],
  );

  const selectedImage = useMemo(
    () =>
      mriImages.find(
        (image) => image.id === selectedMRI,
      ) ?? null,
    [mriImages, selectedMRI],
  );

  const attentionMask = extractMask(attentionResult);
  const yoloMask = extractMask(yoloResult);

  const isInferenceRunning =
    loadingAttention ||
    loadingYOLO ||
    loadingCompare;

  const isWorkspaceBusy =
    isInferenceRunning ||
    savingAnnotation;

  const hasSelectedMRI = Boolean(selectedMRI);

  const lockSelection =
    editorOpen || isWorkspaceBusy;

  /* =======================================================
     LOAD PATIENTS
  ======================================================= */

  const loadPatients = useCallback(async () => {
    setLoadingPatients(true);
    setError(null);

    try {
      const data = await getPatients();

      setPatients(data);

      setSelectedPatient((current) =>
        data.some((patient) => patient.id === current)
          ? current
          : data[0]?.id ?? "",
      );

      setMessage(
        data.length > 0
          ? `${data.length} pasien berhasil dimuat. Pasien pertama dipilih otomatis; kamu tetap bisa menggantinya.`
          : "Belum ada pasien yang dapat diakses oleh akun ini.",
      );
    } catch (err) {
      setError(
        getErrorMessage(err, "Gagal memuat daftar pasien."),
      );

      setPatients([]);
    } finally {
      setLoadingPatients(false);
    }
  }, []);

  useEffect(() => {
    void loadPatients();
  }, [loadPatients]);

  const refreshModelStatus = useCallback(async () => {
    setLoadingModelStatus(true);
    setModelStatusError(null);
    try {
      const status = await getAIModelStatus();
      setModelStatus(status);
    } catch (err) {
      setModelStatusError(
        getErrorMessage(err, "Gagal memeriksa status model AI."),
      );
    } finally {
      setLoadingModelStatus(false);
    }
  }, []);

  useEffect(() => {
    void refreshModelStatus();
  }, [refreshModelStatus]);


  /* =======================================================
     LOAD MRI WHEN PATIENT CHANGES
  ======================================================= */

  useEffect(() => {
    let active = true;

    if (!selectedPatient) {
      setMriImages([]);
      setSelectedMRI("");
      setLoadingMRI(false);
      return () => {
        active = false;
      };
    }

    async function loadMRI() {
      setLoadingMRI(true);
      setError(null);
      setMessage(null);

      setMriImages([]);
      setSelectedMRI("");

      setAttentionResult(null);
      setYoloResult(null);

      setHistory([]);
      setSelectedHistoryId("");
      setStoredMask(null);
      setStoredDetail(null);

      setProvenanceOptions([]);
      setSelectedProvenanceId("");
      setProvenanceError(null);

      setEditorOpen(false);
      setEditorInitialMask(null);
      setEditingRecordId(null);
      setEditorImageId(null);

      try {
        const response = await getPatientMRI(selectedPatient);

        if (!active) return;

        const data = uniqueMRIImagesById(
          Array.isArray(response) ? response : [],
        );

        setMriImages(data);

        // Keep the current selection only when it belongs to this patient.
        // Otherwise select the first unique MRI record.
        setSelectedMRI((current) =>
          data.some((image) => image.id === current)
            ? current
            : data[0]?.id ?? "",
        );

        setMessage(
          data.length > 0
            ? `${data.length} gambar MRI unik ditemukan. Gambar pertama dipilih otomatis.`
            : "Pasien ini belum memiliki gambar MRI.",
        );
      } catch (err) {
        if (!active) return;

        setError(
          getErrorMessage(err, "Gagal mengambil daftar MRI."),
        );

        setMriImages([]);
      } finally {
        if (active) {
          setLoadingMRI(false);
        }
      }
    }

    void loadMRI();

    return () => {
      active = false;
    };
  }, [selectedPatient]);

  /* =======================================================
     LOAD MRI PREVIEW
  ======================================================= */

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;

    /*
     * Batalkan konteks request history/detail sebelumnya.
     */
    historyRequestRef.current += 1;
    detailRequestRef.current += 1;

    if (!selectedMRI) {
      setPreviewUrl(null);
      setLoadingPreview(false);

      setAttentionResult(null);
      setYoloResult(null);

      setHistory([]);
      setSelectedHistoryId("");
      setStoredMask(null);
      setStoredDetail(null);

      setLoadingHistory(false);
      setLoadingHistoryDetail(false);

      return () => {
        active = false;
      };
    }

    async function loadPreview() {
      setLoadingPreview(true);
      setError(null);

      setAttentionResult(null);
      setYoloResult(null);

      setHistory([]);
      setSelectedHistoryId("");
      setStoredMask(null);
      setStoredDetail(null);

      setEditorOpen(false);
      setEditorInitialMask(null);
      setEditingRecordId(null);
      setEditorImageId(null);

      try {
        const blob = await getMRIImageBlob(selectedMRI);

        if (!active) return;

        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
      } catch (err) {
        if (!active) return;

        setPreviewUrl(null);

        setError(
          getErrorMessage(err, "Gagal memuat preview MRI."),
        );
      } finally {
        if (active) {
          setLoadingPreview(false);
        }
      }
    }

    void loadPreview();

    return () => {
      active = false;

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [selectedMRI]);

  /* =======================================================
     LOAD DATASET PROVENANCE OPTIONS
  ======================================================= */

  useEffect(() => {
    let active = true;

    if (!selectedMRI) {
      setProvenanceOptions([]);
      setSelectedProvenanceId("");
      setProvenanceError(null);
      setLoadingProvenanceOptions(false);

      return () => {
        active = false;
      };
    }

    async function loadProvenanceOptions() {
      setLoadingProvenanceOptions(true);
      setProvenanceError(null);

      setProvenanceOptions([]);
      setSelectedProvenanceId("");

      try {
        const options =
          await getDatasetProvenanceOptions(selectedMRI);

        if (!active) return;

        setProvenanceOptions(options);
      } catch (err) {
        if (!active) return;

        setProvenanceOptions([]);

        setProvenanceError(
          getErrorMessage(
            err,
            "Gagal memuat pilihan dataset snapshot.",
          ),
        );
      } finally {
        if (active) {
          setLoadingProvenanceOptions(false);
        }
      }
    }

    void loadProvenanceOptions();

    return () => {
      active = false;
    };
  }, [selectedMRI]);

  /* =======================================================
     LOAD HISTORY FOR SPECIFIC MRI
  ======================================================= */

  const loadHistoryForImage = useCallback(
    async (imageId: string) => {
      const requestId = ++historyRequestRef.current;

      if (selectedMRIRef.current !== imageId) {
        return;
      }

      setLoadingHistory(true);

      try {
        const data = await getSegmentationHistory(imageId);

        if (
          requestId !== historyRequestRef.current ||
          selectedMRIRef.current !== imageId
        ) {
          return;
        }

        setHistory(data);
      } catch (err) {
        if (
          requestId !== historyRequestRef.current ||
          selectedMRIRef.current !== imageId
        ) {
          return;
        }

        setError(
          getErrorMessage(
            err,
            "Gagal memuat riwayat segmentasi.",
          ),
        );

        setHistory([]);
      } finally {
        if (
          requestId === historyRequestRef.current &&
          selectedMRIRef.current === imageId
        ) {
          setLoadingHistory(false);
        }
      }
    },
    [],
  );

  const loadHistory = useCallback(async () => {
    if (!selectedMRI) {
      setHistory([]);
      return;
    }

    await loadHistoryForImage(selectedMRI);
  }, [selectedMRI, loadHistoryForImage]);

  useEffect(() => {
    if (selectedMRI) {
      void loadHistoryForImage(selectedMRI);
    }
  }, [selectedMRI, loadHistoryForImage]);

  /* =======================================================
     LOAD HISTORY DETAIL FOR SPECIFIC RECORD
  ======================================================= */

  const loadHistoryDetail = useCallback(
    async (
      recordId: string,
      imageId: string,
    ) => {
      const requestId = ++detailRequestRef.current;

      if (selectedMRIRef.current !== imageId) {
        return;
      }

      setLoadingHistoryDetail(true);
      setError(null);

      try {
        const detail = await getSegmentationDetail(recordId);

        if (
          requestId !== detailRequestRef.current ||
          selectedMRIRef.current !== imageId
        ) {
          return;
        }

        /*
         * Validasi relasi record dengan MRI aktif.
         */
        if (detail.image_id !== imageId) {
          throw new Error(
            "Hasil segmentasi tidak cocok dengan MRI yang dipilih.",
          );
        }

        const mask = extractStoredMask(detail);

        if (!mask) {
          throw new Error(
            "Mask tidak ditemukan pada detail segmentasi.",
          );
        }

        setSelectedHistoryId(recordId);
        setStoredDetail(detail);
        setStoredMask(mask);

        setMessage(
          `Riwayat segmentasi versi ${detail.version ?? 1} berhasil dibuka.`,
        );
      } catch (err) {
        if (
          requestId !== detailRequestRef.current ||
          selectedMRIRef.current !== imageId
        ) {
          return;
        }

        setError(
          getErrorMessage(
            err,
            "Gagal membuka hasil segmentasi tersimpan.",
          ),
        );
      } finally {
        if (
          requestId === detailRequestRef.current &&
          selectedMRIRef.current === imageId
        ) {
          setLoadingHistoryDetail(false);
        }
      }
    },
    [],
  );

  async function handleLoadHistoryDetail() {
    if (!selectedHistoryId || !selectedMRI) {
      setError("Pilih riwayat segmentasi terlebih dahulu.");
      return;
    }

    await loadHistoryDetail(
      selectedHistoryId,
      selectedMRI,
    );
  }

  /* =======================================================
     QUEUED INFERENCE
     Model loading/inference happens in the dedicated worker process.
  ======================================================= */

  async function runWorkerInference(
    imageId: string,
    requestedModel: "attention_unet" | "yolo11_seg" | "both" | "ensemble",
    confidenceValue: number,
    attentionThresholdValue: number,
  ): Promise<SegmentationDetail[]> {
    const job = await createInferenceJob({
      image_id: imageId,
      requested_model: requestedModel,
      provider: inferenceProvider,
      confidence: confidenceValue,
      attention_threshold: automaticAttentionThreshold ? null : attentionThresholdValue,
      dataset_version_image_id: selectedProvenanceId || null,
    });

    setInferenceProgress(job.progress ?? 0);
    setInferenceStage(job.stage || "Menunggu worker");

    let current = job;
    const maxAttempts = 1800; // 45 minutes at 1.5-second intervals.

    for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
      if (current.status === "completed") break;
      if (current.status === "failed" || current.status === "cancelled") {
        throw new Error(current.error_message || `Inference ${current.status}.`);
      }

      await new Promise<void>((resolve) => window.setTimeout(resolve, 1500));
      current = await getInferenceJob(job.id);
      setInferenceProgress(Math.max(0, Math.min(100, current.progress ?? 0)));
      setInferenceStage(current.stage || current.status);
    }

    if (current.status !== "completed") {
      throw new Error("Inference masih berjalan terlalu lama. Periksa terminal worker dan riwayat job sebelum mencoba ulang.");
    }

    const resultIds = current.result_ids ?? [];
    if (resultIds.length === 0) {
      throw new Error("Worker menyelesaikan job tetapi tidak mengembalikan ID hasil segmentasi.");
    }

    await refreshModelStatus();
    const details = await Promise.all(resultIds.map((id) => getSegmentationDetail(id)));
    return details;
  }

  function detailToInferenceResult(
    detail: SegmentationDetail,
    image: MRIImage | null,
  ): InferenceResult {
    const parameters =
      (detail.parameters ?? {}) as Record<string, unknown>;

    const rawStatistics: unknown = detail.class_statistics ?? {};

    const width = Number(
      parameters.mask_width ??
        parameters.image_width ??
        image?.width ??
        512,
    );

    const height = Number(
      parameters.mask_height ??
        parameters.image_height ??
        image?.height ??
        512,
    );

    const classStatistics = normalizeClassStatistics(rawStatistics);

    const statisticsObject =
      typeof rawStatistics === "object" && rawStatistics !== null
        ? (rawStatistics as Record<string, unknown>)
        : {};

    const rawClasses = statisticsObject.classes;
    const classes =
      Array.isArray(rawClasses) && rawClasses.length > 0
        ? (rawClasses as InferenceResult["classes"])
        : classStatistics;

    const rawDetected = statisticsObject.detected_classes;
    const detected: InferenceResult["detected_classes"] =
      Array.isArray(rawDetected)
        ? (rawDetected as string[] | number[])
        : classStatistics
            .filter((item) =>
              Number(item.pixel_count ?? item.pixels ?? item.area ?? 0) > 0,
            )
            .map((item) => item.class_name ?? String(item.class_id ?? ""));

    if (
      detail.model_name !== "attention_unet" &&
      detail.model_name !== "yolo11_seg" &&
      detail.model_name !== "combined"
    ) {
      throw new Error(
        `Nama model pada hasil segmentasi tidak dikenali: ${String(detail.model_name)}.`,
      );
    }

    const maskData =
      typeof detail.mask_png_base64 === "string"
        ? detail.mask_png_base64.trim()
        : "";

    if (!maskData) {
      throw new Error("Detail segmentasi tidak memiliki mask PNG Base64.");
    }

    const modelKey: InferenceResult["model_key"] = detail.model_name;

    /*
     * Parameter tambahan ditempatkan lebih dahulu.
     * Field inti ditulis setelahnya agar metadata backend tidak
     * menimpa mask, model, maupun statistik yang sudah dinormalisasi.
     */
    return {
      ...(parameters as Partial<InferenceResult>),
      success: true,
      model: detail.model_name,
      model_name: detail.model_name,
      model_key: modelKey,
      inference_time_ms: detail.inference_time_ms ?? undefined,
      confidence: detail.confidence ?? undefined,
      probability_map: parameters.probability_map as InferenceResult["probability_map"],
      recommended_threshold: Number(parameters.recommended_threshold ?? NaN),
      mask: {
        format: "PNG",
        encoding: "base64",
        data: maskData,
        width: Number.isFinite(width) && width > 0 ? width : 512,
        height: Number.isFinite(height) && height > 0 ? height : 512,
      },
      mask_png_base64: maskData,
      classes,
      class_statistics: classStatistics,
      detected_classes: detected,
    };
  }

  async function handleAttentionThresholdChange(value: number) {
    setAutomaticAttentionThreshold(false);
    setAttentionThreshold(value);
    const probabilityData = attentionResult?.probability_map?.data;
    if (!probabilityData) return;
    try {
      const targetWidth = Number(attentionResult?.mask?.width ?? selectedImage?.width ?? 512);
      const targetHeight = Number(attentionResult?.mask?.height ?? selectedImage?.height ?? 512);
      const thresholded = await thresholdProbabilityPng(probabilityData, value, targetWidth, targetHeight);
      setAttentionResult((current) => {
        if (!current) return current;
        return {
          ...current,
          mask: current.mask ? { ...current.mask, data: thresholded.data } : current.mask,
          mask_png_base64: thresholded.data,
          mask_base64: thresholded.data,
          has_foreground: thresholded.hasForeground,
        };
      });
    } catch (error) {
      setError(error instanceof Error ? error.message : "Gagal menerapkan threshold ke probability map.");
    }
  }

  /* =======================================================
     ATTENTION U-NET
  ======================================================= */

  async function handleAttentionInference() {
    const imageId = selectedMRI;
    if (!imageId) { setError("Pilih MRI terlebih dahulu."); return; }
    if (!canRunInference) { setError("Role akun ini tidak memiliki izin inference."); return; }

    setError(null); setMessage(null); setLoadingAttention(true);
    setInferenceProgress(0); setInferenceStage("Membuat inference job");
    try {
      const details = await runWorkerInference(imageId, "attention_unet", confidence, attentionThreshold);
      if (selectedMRIRef.current !== imageId) return;
      const detail = details.find((item) => item.model_name === "attention_unet") ?? details[0];
      if (!detail?.mask_png_base64) throw new Error("Hasil Attention U-Net tidak memiliki file mask.");
      setAttentionResult(detailToInferenceResult(detail, selectedImage));
      if (automaticAttentionThreshold && typeof detail.parameters?.recommended_threshold === "number") setAttentionThreshold(detail.parameters.recommended_threshold);
      setYoloResult(null); setEnsembleResult(null); setStoredMask(null); setStoredDetail(null);
      setMessage("Attention U-Net selesai. Mask telah disimpan otomatis dan tersedia di Segmentation History.");
      await loadHistoryForImage(imageId);
    } catch (err) {
      if (selectedMRIRef.current === imageId) setError(getErrorMessage(err, "Inference Attention U-Net gagal."));
    } finally {
      if (selectedMRIRef.current === imageId) { setLoadingAttention(false); setInferenceProgress(0); setInferenceStage(""); }
    }
  }

  async function handleYOLOInference() {
    const imageId = selectedMRI;
    if (!imageId) { setError("Pilih MRI terlebih dahulu."); return; }
    if (!canRunInference) { setError("Role akun ini tidak memiliki izin inference."); return; }

    setError(null); setMessage(null); setLoadingYOLO(true);
    setInferenceProgress(0); setInferenceStage("Membuat inference job");
    try {
      const details = await runWorkerInference(imageId, "yolo11_seg", confidence, attentionThreshold);
      if (selectedMRIRef.current !== imageId) return;
      const detail = details.find((item) => item.model_name === "yolo11_seg") ?? details[0];
      if (!detail?.mask_png_base64) throw new Error("Hasil YOLO11-Seg tidak memiliki file mask.");
      setYoloResult(detailToInferenceResult(detail, selectedImage));
      setAttentionResult(null); setEnsembleResult(null); setStoredMask(null); setStoredDetail(null);
      setMessage("YOLO11-Seg selesai. Mask telah disimpan otomatis dan tersedia di Segmentation History.");
      await loadHistoryForImage(imageId);
    } catch (err) {
      if (selectedMRIRef.current === imageId) setError(getErrorMessage(err, "Inference YOLO11-Seg gagal."));
    } finally {
      if (selectedMRIRef.current === imageId) { setLoadingYOLO(false); setInferenceProgress(0); setInferenceStage(""); }
    }
  }

  async function handleCompare() {
    const imageId = selectedMRI;
    if (!imageId) { setError("Pilih MRI terlebih dahulu."); return; }
    if (!canRunInference) { setError("Role akun ini tidak memiliki izin inference."); return; }

    setError(null); setMessage(null); setLoadingCompare(true);
    setInferenceProgress(0); setInferenceStage("Membuat job perbandingan");
    try {
      const details = await runWorkerInference(imageId, "both", confidence, attentionThreshold);
      if (selectedMRIRef.current !== imageId) return;
      const attention = details.find((item) => item.model_name === "attention_unet");
      const yolo = details.find((item) => item.model_name === "yolo11_seg");
      if (!attention?.mask_png_base64 || !yolo?.mask_png_base64) {
        throw new Error("Job selesai tetapi hasil kedua model tidak lengkap.");
      }
      setAttentionResult(detailToInferenceResult(attention, selectedImage));
      if (automaticAttentionThreshold && typeof attention.parameters?.recommended_threshold === "number") setAttentionThreshold(attention.parameters.recommended_threshold);
      setYoloResult(detailToInferenceResult(yolo, selectedImage));
      setEnsembleResult(null);
      setStoredMask(null); setStoredDetail(null);
      setMessage("Kedua model selesai. Hasil masing-masing telah disimpan dan ditampilkan sebagai overlay.");
      await loadHistoryForImage(imageId);
    } catch (err) {
      if (selectedMRIRef.current === imageId) setError(getErrorMessage(err, "Perbandingan model gagal."));
    } finally {
      if (selectedMRIRef.current === imageId) { setLoadingCompare(false); setInferenceProgress(0); setInferenceStage(""); }
    }
  }

  async function handleEnsembleInference() {
    const imageId = selectedMRI;
    if (!imageId) { setError("Pilih MRI terlebih dahulu."); return; }
    if (!canRunInference) { setError("Role akun ini tidak memiliki izin inference."); return; }
    setError(null); setMessage(null); setLoadingCompare(true);
    setInferenceProgress(0); setInferenceStage("Menjalankan Ensemble");
    try {
      const details = await runWorkerInference(imageId, "ensemble", confidence, attentionThreshold);
      if (selectedMRIRef.current !== imageId) return;
      const detail = details.find((item) => item.model_name === "combined");
      const attention = details.find((item) => item.model_name === "attention_unet");
      const yolo = details.find((item) => item.model_name === "yolo11_seg");
      if (!detail?.mask_png_base64 || !attention?.mask_png_base64 || !yolo?.mask_png_base64) throw new Error("Ensemble tidak mengembalikan ketiga hasil model yang diperlukan.");
      setAttentionResult(detailToInferenceResult(attention, selectedImage));
      setYoloResult(detailToInferenceResult(yolo, selectedImage));
      if (automaticAttentionThreshold && typeof attention.parameters?.recommended_threshold === "number") setAttentionThreshold(attention.parameters.recommended_threshold);
      setEnsembleResult(detailToInferenceResult(detail, selectedImage));
      setStoredMask(null); setStoredDetail(null);
      setMessage("Ensemble selesai: hanya irisan foreground Attention U-Net dan instance YOLO yang dipertahankan.");
      await loadHistoryForImage(imageId);
    } catch (err) {
      if (selectedMRIRef.current === imageId) setError(getErrorMessage(err, "Inference Ensemble gagal."));
    } finally {
      if (selectedMRIRef.current === imageId) { setLoadingCompare(false); setInferenceProgress(0); setInferenceStage(""); }
    }
  }

  /* =======================================================
     OPEN NEW MANUAL ANNOTATION
  ======================================================= */

  function handleOpenNewAnnotation() {
    if (!canAnnotate) {
      setError("Role akun ini tidak memiliki izin anotasi.");
      return;
    }

    if (!selectedMRI || !previewUrl || loadingPreview) {
      setError("Pilih dan tunggu gambar MRI selesai dimuat.");
      return;
    }

    setError(null);
    setMessage(null);

    setEditorInitialMask(null);
    setEditorMaskSchema("semantic");
    setEditorTitle("Manual Segmentation Annotation");
    setEditingRecordId(null);
    setEditorImageId(selectedMRI);
    setEditorOpen(true);
  }

  /* =======================================================
     OPEN EDITOR FROM INFERENCE RESULT
  ======================================================= */

  function handleAnnotateInference(
    result: InferenceResult | null,
    title: string,
    maskSchema: "semantic" | "binary_foreground",
  ) {
    if (!canAnnotate) {
      setError("Role akun ini tidak memiliki izin anotasi.");
      return;
    }

    if (!previewUrl || !selectedMRI || loadingPreview) {
      setError("Gambar MRI belum siap.");
      return;
    }

    const mask = extractMask(result);

    if (!mask) {
      setError("Mask hasil inference tidak tersedia.");
      return;
    }

    setError(null);
    setMessage(null);

    setEditorInitialMask(mask);
    setEditorMaskSchema(maskSchema);
    setEditorTitle(title);
    setEditingRecordId(null);
    setEditorImageId(selectedMRI);
    setEditorOpen(true);
  }

  /* =======================================================
     OPEN EDITOR FROM SAVED HISTORY
  ======================================================= */

  function handleEditStoredAnnotation() {
    if (!canAnnotate) {
      setError("Role akun ini tidak memiliki izin anotasi.");
      return;
    }

    if (
      !storedDetail ||
      !storedMask ||
      !previewUrl ||
      !selectedMRI
    ) {
      setError("Buka hasil segmentasi tersimpan terlebih dahulu.");
      return;
    }

    setEditorInitialMask(storedMask);

    const storedMaskSchema =
      storedDetail.parameters?.mask_label_schema ??
      storedDetail.parameters?.label_schema ??
      storedDetail.parameters?.source_label_schema;

    setEditorMaskSchema(
      storedMaskSchema === "binary_foreground" ||
      (
        storedMaskSchema == null &&
        storedDetail.model_name === "attention_unet"
      )
        ? "binary_foreground"
        : "semantic",
    );

    setEditorTitle(
      `Edit annotation · ${storedDetail.model_name}`,
    );

    /*
     * Prediksi AI tidak ditimpa.
     * Prediction dibuat sebagai anotasi manual baru.
     * Hanya record manual/edited yang dapat diperbarui.
     */
    const isManualRecord =
      storedDetail.model_name === "manual" &&
      (
        storedDetail.result_type === "manual" ||
        storedDetail.result_type === "edited"
      );

    setEditingRecordId(
      isManualRecord ? storedDetail.id : null,
    );

    setEditorImageId(selectedMRI);
    setEditorOpen(true);
    setError(null);
    setMessage(null);
  }

  /* =======================================================
     SAVE MANUAL ANNOTATION
  ======================================================= */

  async function handleSaveAnnotation(
    maskBase64: string,
    statistics: Record<string, unknown>,
  ) {
    const imageId = editorImageId;
    const recordId = editingRecordId;
    const provenanceId = selectedProvenanceId;

    if (!imageId) {
      throw new Error(
        "Konteks MRI editor tidak ditemukan. Tutup editor dan buka kembali.",
      );
    }

    if (!canAnnotate) {
      throw new Error(
        "Role akun ini tidak memiliki izin anotasi.",
      );
    }

    if (!maskBase64.trim()) {
      throw new Error("Mask anotasi kosong.");
    }

    setSavingAnnotation(true);
    setError(null);
    setMessage(null);

    try {
      const isBinaryMask =
        editorMaskSchema === "binary_foreground";

      const savedLabelSchema = isBinaryMask
        ? "binary_foreground"
        : "with_background";

      const parameters: SegmentationSavePayload["parameters"] = {
        label_schema: savedLabelSchema,
        source_label_schema: savedLabelSchema,
        mask_label_schema: savedLabelSchema,
        num_classes: isBinaryMask ? 2 : 4,

        class_mapping: isBinaryMask
          ? {
              "0": "Background",
              "1": "Tumor",
            }
          : {
              "0": "Background",
              "1": "Glioma",
              "2": "Meningioma",
              "3": "Pituitary",
            },

        annotation_source: "manual",
        editor_statistics: statistics,
      };

      let savedRecord: SegmentationRecord;

      if (recordId) {
        const updatePayload: SegmentationUpdatePayload = {
          mask_png_base64: maskBase64,

          class_statistics: {
            editor_statistics: statistics,
          },

          parameters,
        };

        savedRecord = await updateSegmentationResult(
          recordId,
          updatePayload,
        );
      } else {
        const payload: SegmentationSavePayload = {
          image_id: imageId,
          model_name: "manual",
          result_type: "manual",
          mask_png_base64: maskBase64,

          dataset_version_image_id:
            provenanceId || null,

          class_statistics: {
            editor_statistics: statistics,
          },

          parameters,

          inference_time_ms: 0,
          confidence: 1,
        };

        savedRecord = await saveSegmentationResult(payload);
      }

      /*
       * Jangan memperbarui tampilan MRI lain jika user
       * sudah berpindah konteks.
       */
      if (selectedMRIRef.current !== imageId) {
        return;
      }

      setEditorOpen(false);
      setEditorInitialMask(null);
      setEditorMaskSchema("semantic");
      setEditingRecordId(null);
      setEditorImageId(null);

      const selectedProvenance = provenanceOptions.find(
        (option) => option.id === provenanceId,
      );

      setMessage(
        recordId
          ? "Anotasi berhasil diperbarui. Provenance sebelumnya dipertahankan."
          : selectedProvenance
            ? `Anotasi manual berhasil disimpan dengan provenance ${selectedProvenance.dataset_name} v${selectedProvenance.version_number}.`
            : "Anotasi manual berhasil disimpan tanpa provenance dataset.",
      );

      await loadHistoryForImage(imageId);

      if (selectedMRIRef.current === imageId) {
        await loadHistoryDetail(savedRecord.id, imageId);
      }
    } catch (err) {
      const errorMessage = getErrorMessage(
        err,
        "Gagal menyimpan anotasi.",
      );

      setError(errorMessage);

      throw new Error(errorMessage);
    } finally {
      setSavingAnnotation(false);
    }
  }

  /* =======================================================
     CLOSE EDITOR
  ======================================================= */

  function handleCloseEditor() {
    if (savingAnnotation) return;

    setEditorOpen(false);
    setEditorInitialMask(null);
    setEditorMaskSchema("semantic");
    setEditingRecordId(null);
    setEditorImageId(null);
  }

  /* =======================================================
     RESET RESULTS
  ======================================================= */

  function clearResults() {
    if (isWorkspaceBusy || editorOpen) {
      return;
    }

    setAttentionResult(null);
    setYoloResult(null);

    setStoredMask(null);
    setStoredDetail(null);

    setSelectedHistoryId("");

    setError(null);
    setMessage("Hasil workspace dibersihkan.");
  }

  /* =======================================================
     RENDER
  ======================================================= */

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 md:px-8">
      <div className="mx-auto max-w-7xl space-y-6">

        {/* HEADER */}

        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-blue-600">
              BRAIN TUMOR SEGMENTATION
            </p>

            <h1 className="mt-1 text-2xl font-bold text-slate-900 md:text-3xl">
              Segmentation Workspace
            </h1>

            <p className="mt-2 max-w-3xl text-sm text-slate-500">
              Workspace untuk visualisasi MRI, inference AI,
              perbandingan model, dan anotasi segmentasi manual.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700">
              Role: {role || "Unknown"}
            </span>

            <button
              type="button"
              onClick={clearResults}
              disabled={
                (
                  !attentionResult &&
                  !yoloResult &&
                  !storedMask
                ) ||
                isWorkspaceBusy ||
                editorOpen
              }
              className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Reset hasil
            </button>
          </div>
        </header>

        {/* ROLE INFORMATION */}

        <section className="rounded-xl border border-blue-200 bg-blue-50 p-4">
          <p className="text-sm font-semibold text-blue-900">
            Hak akses: {role || "Unknown"}
          </p>

          <p className="mt-1 text-sm text-blue-800">
            {getRoleDescription(role)}
          </p>
        </section>

        {/* PATIENT SELECTION */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-slate-900">
                Patient Selection
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Daftar pasien mengikuti hak akses akun.
              </p>
            </div>

            <button
              type="button"
              onClick={() => void loadPatients()}
              disabled={loadingPatients || lockSelection}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {loadingPatients ? "Memuat..." : "Refresh pasien"}
            </button>
          </div>

          <div className="mt-4">
            <label className="mb-2 block text-sm font-medium text-slate-700">
              Pilih pasien
            </label>

            <select
              value={selectedPatient}
              onChange={(event) =>
                setSelectedPatient(event.target.value)
              }
              disabled={loadingPatients || lockSelection}
              className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-blue-500 disabled:bg-slate-100"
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
          </div>

          {selectedPatientData && (
            <div className="mt-4 grid gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <p className="text-xs text-slate-500">
                  Patient code
                </p>
                <p className="mt-1 font-semibold text-slate-800">
                  {selectedPatientData.patient_code || "-"}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">
                  Subject label
                </p>
                <p className="mt-1 font-semibold text-slate-800">
                  {selectedPatientData.subject_label || "-"}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">
                  Patient ID
                </p>
                <p className="mt-1 break-all font-medium text-slate-800">
                  {selectedPatientData.id}
                </p>
              </div>
            </div>
          )}
        </section>

        {/* MRI SELECTION */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="font-semibold text-slate-900">
            MRI Selection
          </h2>

          <p className="mt-1 text-sm text-slate-500">
            Pilih gambar MRI dari pasien yang dipilih.
          </p>

          <div className="mt-4">
            <label className="mb-2 block text-sm font-medium text-slate-700">
              Gambar MRI
            </label>

            <select
              value={selectedMRI}
              onChange={(event) =>
                setSelectedMRI(event.target.value)
              }
              disabled={
                !selectedPatient ||
                loadingMRI ||
                mriImages.length === 0 ||
                lockSelection
              }
              className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-blue-500 disabled:bg-slate-100"
            >
              <option value="">
                {loadingMRI
                  ? "Memuat MRI..."
                  : "-- Pilih gambar MRI --"}
              </option>

              {mriImages.map((image) => (
                <option key={image.id} value={image.id}>
                  {getMRIName(image)}
                  {image.slice_number !== undefined
                    ? ` — Slice ${image.slice_number}`
                    : ""}
                </option>
              ))}
            </select>
          </div>

          {selectedImage && (
            <div className="mt-4 grid gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <p className="text-xs text-slate-500">Filename</p>
                <p className="mt-1 break-all font-medium text-slate-800">
                  {getMRIName(selectedImage)}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Image ID</p>
                <p className="mt-1 break-all font-medium text-slate-800">
                  {selectedImage.id}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">Dimensions</p>
                <p className="mt-1 font-medium text-slate-800">
                  {selectedImage.width && selectedImage.height
                    ? `${selectedImage.width} × ${selectedImage.height}`
                    : "-"}
                </p>
              </div>

              <div>
                <p className="text-xs text-slate-500">File size</p>
                <p className="mt-1 font-medium text-slate-800">
                  {formatFileSize(selectedImage.file_size)}
                </p>
              </div>
            </div>
          )}

          {/* DATASET SNAPSHOT PROVENANCE */}

          {selectedImage && (
            <div className="mt-5 rounded-xl border border-indigo-200 bg-indigo-50/50 p-4">
              <div>
                <h3 className="font-semibold text-slate-900">
                  Dataset Snapshot Provenance
                </h3>

                <p className="mt-1 text-sm text-slate-600">
                  Hubungkan hasil segmentasi dengan versi dataset
                  yang berisi gambar MRI ini. Pemilihan provenance
                  bersifat opsional.
                </p>
              </div>

              <div className="mt-4">
                <label
                  htmlFor="dataset-provenance"
                  className="mb-2 block text-sm font-medium text-slate-700"
                >
                  Dataset snapshot
                </label>

                <select
                  id="dataset-provenance"
                  value={selectedProvenanceId}
                  onChange={(event) =>
                    setSelectedProvenanceId(event.target.value)
                  }
                  disabled={
                    loadingProvenanceOptions ||
                    provenanceOptions.length === 0 ||
                    lockSelection
                  }
                  className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-indigo-500 disabled:bg-slate-100"
                >
                  <option value="">
                    {loadingProvenanceOptions
                      ? "Memuat dataset snapshot..."
                      : provenanceOptions.length > 0
                        ? "-- Tanpa provenance dataset --"
                        : "-- Tidak ada snapshot untuk MRI ini --"}
                  </option>

                  {provenanceOptions.map((option) => (
                    <option
                      key={option.id}
                      value={option.id}
                    >
                      {option.dataset_name}
                      {" · Version "}
                      {option.version_number}
                      {" · "}
                      {option.original_filename}
                    </option>
                  ))}
                </select>
              </div>

              {loadingProvenanceOptions && (
                <p className="mt-2 text-xs text-slate-500">
                  Sedang mengambil daftar snapshot dataset...
                </p>
              )}

              {provenanceError && (
                <p
                  role="alert"
                  className="mt-2 text-sm text-red-700"
                >
                  {provenanceError}
                </p>
              )}

              {!loadingProvenanceOptions &&
                !provenanceError &&
                provenanceOptions.length === 0 && (
                  <p className="mt-2 text-xs text-slate-500">
                    MRI ini belum terdaftar dalam snapshot dataset
                    yang dapat diakses oleh akun ini. Hasil tetap
                    dapat disimpan tanpa provenance.
                  </p>
                )}

              {selectedProvenanceId && (
                <div className="mt-3 rounded-lg border border-indigo-200 bg-white p-3">
                  {provenanceOptions
                    .filter(
                      (option) =>
                        option.id === selectedProvenanceId,
                    )
                    .map((option) => (
                      <div
                        key={option.id}
                        className="space-y-1 text-sm"
                      >
                        <p className="font-semibold text-indigo-900">
                          {option.dataset_name} · Version{" "}
                          {option.version_number}
                        </p>

                        <p className="text-slate-600">
                          File: {option.original_filename}
                        </p>

                        <p className="break-all text-xs text-slate-500">
                          Snapshot image ID: {option.id}
                        </p>

                        <p className="break-all text-xs text-slate-500">
                          SHA-256: {option.sha256 || "Tidak tersedia"}
                        </p>
                      </div>
                    ))}
                </div>
              )}
            </div>
          )}
        </section>

        {/* ERROR AND SUCCESS */}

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

        <section>
          <div className="mb-3">
            <h2 className="text-lg font-bold text-slate-900">
              Original MRI
            </h2>

            <p className="text-sm text-slate-500">
              Gambar MRI asli sebelum proses segmentasi.
            </p>
          </div>

          <div className="max-w-4xl">
            <SegmentationViewer
              title="Original MRI"
              imageUrl={previewUrl}
              loading={loadingPreview}
              allowOverlay={false}
            />
          </div>
        </section>

        {/* MANUAL ANNOTATION ENTRY */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-semibold text-slate-900">
                Manual Annotation Workspace
              </h2>

              <p className="mt-1 max-w-2xl text-sm text-slate-500">
                Buat mask anotasi baru atau gunakan hasil AI
                sebagai dasar anotasi manual.
              </p>
            </div>

            {canAnnotate ? (
              <button
                type="button"
                onClick={handleOpenNewAnnotation}
                disabled={
                  !selectedMRI ||
                  !previewUrl ||
                  loadingPreview ||
                  isWorkspaceBusy ||
                  editorOpen
                }
                className="rounded-xl bg-emerald-600 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                + Buat anotasi manual
              </button>
            ) : (
              <span className="rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-500">
                Akses anotasi tidak tersedia
              </span>
            )}
          </div>

          {!selectedMRI && (
            <p className="mt-3 text-sm text-slate-500">
              Pilih MRI terlebih dahulu untuk memulai anotasi.
            </p>
          )}

          {canAnnotate && (
            <div className="mt-4 grid gap-2 sm:grid-cols-3">
              <div className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
                <strong>Glioma</strong>
                <p className="mt-1 text-xs">Class ID 1</p>
              </div>

              <div className="rounded-lg bg-blue-50 p-3 text-sm text-blue-800">
                <strong>Meningioma</strong>
                <p className="mt-1 text-xs">Class ID 2</p>
              </div>

              <div className="rounded-lg bg-green-50 p-3 text-sm text-green-800">
                <strong>Pituitary</strong>
                <p className="mt-1 text-xs">Class ID 3</p>
              </div>
            </div>
          )}
        </section>

        {/* AI MODEL STATUS */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-slate-900">AI Model Readiness</h2>
              <p className="mt-1 text-sm text-slate-500">
                Inference diproses oleh worker terpisah. Pada pengembangan lokal worker dapat berjalan bersama API; pada deployment, jalankan proses worker khusus. Model dimuat saat diperlukan dari sumber yang dikonfigurasi.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void refreshModelStatus()}
                disabled={loadingModelStatus}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {loadingModelStatus ? "Memeriksa..." : "Refresh status"}
              </button>
            </div>
          </div>

          {modelStatusError && (
            <p role="alert" className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              {modelStatusError}
            </p>
          )}

          {modelStatus && (
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              {([
                ["attention_unet", "Attention U-Net"],
                ["yolo11_seg", "YOLO11-Seg"],
              ] as const).map(([key, label]) => {
                const model = modelStatus.models[key];
                const externallyManaged =
                  modelStatus.execution_mode === "dedicated_worker";
                return (
                  <div key={key} className="rounded-xl border border-slate-200 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-slate-800">{label}</span>
                      <span className={`rounded-full px-2 py-1 text-xs font-semibold ${
                        model.loaded
                          ? "bg-emerald-100 text-emerald-700"
                          : externallyManaged
                            ? "bg-blue-100 text-blue-700"
                            : "bg-rose-100 text-rose-700"
                      }`}>
                        {model.loading
                          ? "Loading"
                          : model.loaded
                            ? "Ready"
                            : externallyManaged
                              ? "Worker-managed"
                              : "Not loaded"}
                      </span>
                    </div>
                    {model.error && !externallyManaged && (
                      <p className="mt-2 break-words text-xs text-rose-700">{model.error}</p>
                    )}
                  </div>
                );
              })}
              <div className="rounded-xl border border-slate-200 p-3">
                <p className="text-xs text-slate-500">Compute device</p>
                <p className="mt-1 text-sm font-semibold text-slate-800">
                  {modelStatus.execution_mode === "dedicated_worker"
                    ? "Dedicated AI worker"
                    : modelStatus.device.toUpperCase()}
                </p>
                <p className="mt-1 text-xs text-slate-500">Source: {modelStatus.source}</p>
                <p className="mt-1 text-xs text-slate-500">
                  {modelStatus.execution_mode === "dedicated_worker"
                    ? "Status ini hanya melaporkan proses API. Worker memuat model pada proses terpisah."
                    : "Model dimuat secara lazy saat inference pertama dijalankan."}
                </p>
              </div>
            </div>
          )}
        </section>

        {/* INFERENCE CONTROLS */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <h2 className="font-semibold text-slate-900">
              AI Inference Controls
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Jalankan model segmentasi pada MRI yang dipilih.
            </p>
          </div>

          {canRunInference ? (
            <div className="mt-5 space-y-5">
              <div>
                <label htmlFor="inference-provider" className="mb-2 block text-sm font-medium text-slate-700">
                  Inference worker provider
                </label>
                <select
                  id="inference-provider"
                  value={inferenceProvider}
                  onChange={(event) => setInferenceProvider(event.target.value as InferenceProvider)}
                  disabled={isInferenceRunning}
                  className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm outline-none focus:border-blue-500 disabled:bg-slate-100"
                >
                  <option value="codespaces">GitHub Codespaces — CPU inference worker</option>
                </select>
                <p className="mt-1 text-xs text-slate-500">
                  Job disimpan di Neon dan diproses oleh worker GitHub Codespaces selama Codespace aktif. Worker menjalankan model lokal pada CPU.
                </p>
              </div>
              <div>
                <label className="mb-2 flex items-center gap-2 text-sm text-slate-700">
                  <input type="checkbox" checked={automaticAttentionThreshold} onChange={(event) => setAutomaticAttentionThreshold(event.target.checked)} />
                  Gunakan rekomendasi threshold otomatis (Otsu)
                </label>
                <div className="mb-2 flex items-center justify-between">
                  <label className="text-sm font-medium text-slate-700">
                    Attention U-Net tumor foreground threshold
                  </label>
                  <span className="text-sm font-bold text-slate-800">
                    {automaticAttentionThreshold ? "AUTO" : attentionThreshold.toFixed(2)}
                  </span>
                </div>
                <input
                  type="range"
                  min="0.01"
                  max="1"
                  step="0.01"
                  value={attentionThreshold}
                  onChange={(event) => { void handleAttentionThresholdChange(Number(event.target.value)); }}
                  disabled={isInferenceRunning || automaticAttentionThreshold}
                  className="w-full accent-violet-600"
                />
                <p className="mt-1 text-xs text-slate-500">
                  Slider menerapkan threshold ke probability map tersimpan tanpa menjalankan inference ulang. Untuk mempertahankan mask hasil threshold terbaru ke riwayat, simpan sebagai versi anotasi setelah pemeriksaan.
                  Attention U-Net mengikuti pipeline evaluasi v11.1: probabilitas foreground = 1 - probabilitas Background. Background tidak dihitung sebagai deteksi tumor. Default threshold 0.03; kalibrasi final tetap perlu diverifikasi terhadap hasil cross-validation.
                </p>
              </div>

              <div>
                <div className="mb-2 flex items-center justify-between">
                  <label className="text-sm font-medium text-slate-700">
                    YOLO11 confidence threshold
                  </label>

                  <span className="text-sm font-bold text-slate-800">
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
                  disabled={isInferenceRunning}
                  className="w-full accent-blue-600"
                />

                <p className="mt-1 text-xs text-slate-500">
Nilai default YOLO11-Seg adalah 0.25.
                </p>
              </div>

              {isInferenceRunning && (
                <div className="rounded-xl border border-blue-200 bg-blue-50 p-3" role="status" aria-live="polite">
                  <div className="flex items-center justify-between gap-3 text-sm">
                    <span className="font-semibold text-blue-900">{inferenceStage || "Inference berjalan"}</span>
                    <span className="font-bold tabular-nums text-blue-900">{inferenceProgress}%</span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-blue-100">
                    <div className="h-full rounded-full bg-blue-600 transition-all" style={{ width: `${inferenceProgress}%` }} />
                  </div>
                  <p className="mt-2 text-xs text-blue-800">Pastikan proses inference worker tetap aktif sampai job selesai.</p>
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleAttentionInference}
                  disabled={
                    !hasSelectedMRI ||
                    loadingPreview ||
                    isInferenceRunning
                  }
                  className="rounded-xl bg-blue-600 px-4 py-3 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {loadingAttention
                    ? "Processing..."
                    : "Run Attention U-Net"}
                </button>

                <button
                  type="button"
                  onClick={handleYOLOInference}
                  disabled={
                    !hasSelectedMRI ||
                    loadingPreview ||
                    isInferenceRunning
                  }
                  className="rounded-xl bg-violet-600 px-4 py-3 text-sm font-semibold text-white hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {loadingYOLO
                    ? "Processing..."
                    : "Run YOLO11-Seg"}
                </button>

                <button
                  type="button"
                  onClick={handleCompare}
                  disabled={
                    !hasSelectedMRI ||
                    loadingPreview ||
                    isInferenceRunning
                  }
                  className="rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {loadingCompare
                    ? "Comparing..."
                    : "Run Both Models"}
                </button>
                <button
                  type="button"
                  onClick={handleEnsembleInference}
                  disabled={!hasSelectedMRI || loadingPreview || isInferenceRunning}
                  className="rounded-xl bg-emerald-700 px-4 py-3 text-sm font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Run Ensemble
                </button>
              </div>
            </div>
          ) : (
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
              Role {role} hanya dapat melihat MRI dan hasil
              segmentasi. Inference hanya tersedia untuk admin
              dan researcher.
            </div>
          )}
        </section>

        {/* LEGEND */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5">
          <h2 className="font-semibold text-slate-900">
            Segmentation Legend
          </h2>

          <div className="mt-3 flex flex-wrap gap-5">
            {[
              { id: 1, name: TUMOR_CLASSES[1], color: "bg-red-500" },
              { id: 2, name: TUMOR_CLASSES[2], color: "bg-blue-500" },
              { id: 3, name: TUMOR_CLASSES[3], color: "bg-green-500" },
            ].map((item) => (
              <div
                key={item.id}
                className="flex items-center gap-2"
              >
                <span
                  className={`h-3 w-3 rounded-full ${item.color}`}
                />

                <span className="text-sm text-slate-700">
                  {item.name}
                </span>
              </div>
            ))}
          </div>
        </section>

        {/* INFERENCE RESULTS */}

        <section>
          <div className="mb-3">
            <h2 className="text-lg font-bold text-slate-900">
              Segmentation Results
            </h2>

            <p className="text-sm text-slate-500">
              Perbandingan overlay hasil model terhadap MRI asli.
            </p>
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <div className="space-y-3">
              <SegmentationViewer
                title="Attention U-Net"
                imageUrl={previewUrl}
                maskBase64={attentionMask}
                labelSchema="binary_foreground"
                loading={
                  loadingPreview ||
                  loadingAttention ||
                  loadingCompare
                }
              />

              {attentionResult && (
                <div className="grid gap-2 sm:grid-cols-2">

                  {canAnnotate && (
                    <button
                      type="button"
                      onClick={() =>
                        handleAnnotateInference(
                          attentionResult,
                          "Annotate · Attention U-Net",
                          "binary_foreground",
                        )
                      }
                      disabled={isWorkspaceBusy || editorOpen}
                      className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50"
                    >
                      Edit sebagai anotasi
                    </button>
                  )}
                </div>
              )}
            </div>

            <div className="space-y-3">
              <SegmentationViewer
                title="YOLO11-Seg"
                imageUrl={previewUrl}
                maskBase64={yoloMask}
                loading={
                  loadingPreview ||
                  loadingYOLO ||
                  loadingCompare
                }
              />

              {yoloResult && (
                <div className="grid gap-2 sm:grid-cols-2">

                  {canAnnotate && (
                    <button
                      type="button"
                      onClick={() =>
                        handleAnnotateInference(
                          yoloResult,
                          "Annotate · YOLO11-Seg",
                          "semantic",
                        )
                      }
                      disabled={isWorkspaceBusy || editorOpen}
                      className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50"
                    >
                      Edit sebagai anotasi
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </section>

        {attentionResult?.probability_map?.data && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="font-semibold text-slate-900">Attention U-Net · Foreground probability map</h3>
            <p className="mt-1 text-xs text-slate-500">16-bit grayscale PNG dari 1 − P(background). Rekomendasi Otsu: {Number(attentionResult.recommended_threshold ?? attentionThreshold).toFixed(3)}.</p>
            <img className="mt-3 max-h-[520px] w-full rounded-lg bg-black object-contain" src={`data:image/png;base64,${attentionResult.probability_map.data}`} alt="Attention U-Net foreground probability map" />
          </section>
        )}
        {ensembleResult && (
          <section className="rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm">
            <SegmentationViewer title="Ensemble · Attention U-Net ∩ YOLO11-Seg" imageUrl={previewUrl} maskBase64={extractMask(ensembleResult)} labelSchema="with_background" loading={loadingCompare} />
            <p className="mt-2 text-xs text-slate-500">Irisan konservatif; jika kedua model tidak sepakat, piksel tidak dimasukkan ke mask.</p>
          </section>
        )}

        {/* MODEL STATISTICS */}

        <section>
          <h2 className="mb-3 text-lg font-bold text-slate-900">
            Model Performance
          </h2>

          <div className="grid gap-5 xl:grid-cols-2">
            <ModelResultCard
              title="Attention U-Net Statistics"
              result={attentionResult}
              modelName="attention_unet"
            />

            <ModelResultCard
              title="YOLO11-Seg Statistics"
              result={yoloResult}
              modelName="yolo11_seg"
            />
          </div>
        </section>

        {/* SAVED HISTORY */}

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold text-slate-900">
                Segmentation History
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Hasil segmentasi yang disimpan untuk MRI ini.
              </p>
            </div>

            <button
              type="button"
              onClick={() => void loadHistory()}
              disabled={
                !selectedMRI ||
                loadingHistory ||
                isWorkspaceBusy ||
                editorOpen
              }
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {loadingHistory ? "Memuat..." : "Refresh history"}
            </button>
          </div>

          {!selectedMRI ? (
            <p className="mt-4 text-sm text-slate-500">
              Pilih MRI untuk melihat riwayat segmentasi.
            </p>
          ) : history.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">
              {loadingHistory
                ? "Memuat riwayat..."
                : "Belum ada hasil segmentasi tersimpan."}
            </p>
          ) : (
            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-2 block text-sm font-medium text-slate-700">
                  Pilih hasil tersimpan
                </label>

                <select
                  value={selectedHistoryId}
                  onChange={(event) => {
                    detailRequestRef.current += 1;

                    setSelectedHistoryId(event.target.value);
                    setStoredDetail(null);
                    setStoredMask(null);
                    setError(null);
                  }}
                  disabled={
                    loadingHistoryDetail ||
                    isWorkspaceBusy ||
                    editorOpen
                  }
                  className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm disabled:bg-slate-100"
                >
                  <option value="">-- Pilih riwayat --</option>

                  {history.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.model_name} · {item.result_type}
                      {" · "}
                      Version {item.version ?? 1}
                      {" · "}
                      {formatDate(item.created_at)}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="button"
                onClick={() => void handleLoadHistoryDetail()}
                disabled={
                  !selectedHistoryId ||
                  loadingHistoryDetail ||
                  isWorkspaceBusy ||
                  editorOpen
                }
                className="rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loadingHistoryDetail
                  ? "Membuka..."
                  : "Buka hasil tersimpan"}
              </button>
            </div>
          )}

          {storedDetail && storedMask && (
            <div className="mt-5 space-y-4 border-t border-slate-200 pt-5">
              <div className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <p className="text-xs text-slate-500">Model</p>
                  <p className="mt-1 font-semibold text-slate-800">
                    {storedDetail.model_name}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-500">
                    Result type
                  </p>
                  <p className="mt-1 font-semibold text-slate-800">
                    {storedDetail.result_type}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-500">Version</p>
                  <p className="mt-1 font-semibold text-slate-800">
                    {storedDetail.version ?? 1}
                  </p>
                </div>

                <div>
                  <p className="text-xs text-slate-500">Created</p>
                  <p className="mt-1 font-semibold text-slate-800">
                    {formatDate(storedDetail.created_at)}
                  </p>
                </div>
              </div>

              <SegmentationViewer
                title={`Saved result · ${storedDetail.model_name}`}
                imageUrl={previewUrl}
                maskBase64={storedMask}
                loading={loadingPreview}
              />

              {canAnnotate && (
                <button
                  type="button"
                  onClick={handleEditStoredAnnotation}
                  disabled={isWorkspaceBusy || editorOpen}
                  className="w-full rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-50"
                >
                  Edit hasil tersimpan sebagai anotasi
                </button>
              )}
            </div>
          )}
        </section>

        {/* DISCLAIMER */}

        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Workspace ini merupakan alat penelitian dan visualisasi
          segmentasi citra MRI. Hasil model bukan diagnosis medis
          dan tidak boleh digunakan sebagai satu-satunya dasar
          keputusan klinis.
        </div>
      </div>

      {/* SEGMENTATION EDITOR MODAL */}

      {editorOpen && previewUrl && editorImageId && (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-950/80 p-3 md:p-6">
          <div className="mx-auto my-4 max-w-7xl rounded-2xl bg-white p-4 shadow-2xl md:p-6">
            <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-emerald-600">
                  Interactive Segmentation Workspace
                </p>

                <h2 className="mt-1 text-xl font-bold text-slate-900">
                  {editorTitle}
                </h2>

                <p className="mt-1 text-sm text-slate-500">
                  MRI:{" "}
                  {selectedImage
                    ? getMRIName(selectedImage)
                    : editorImageId}
                </p>

                <p className="mt-1 text-xs text-slate-400">
                  MRI ID: {editorImageId}
                </p>
              </div>

              <button
                type="button"
                onClick={handleCloseEditor}
                disabled={savingAnnotation}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
              >
                Tutup editor
              </button>
            </div>

            <SegmentationEditor
              imageUrl={previewUrl}
              initialMaskBase64={editorInitialMask}
              maskSchema={editorMaskSchema}
              title={editorTitle}
              onSave={handleSaveAnnotation}
              onClose={handleCloseEditor}
            />
          </div>
        </div>
      )}
    </main>
  );
}
