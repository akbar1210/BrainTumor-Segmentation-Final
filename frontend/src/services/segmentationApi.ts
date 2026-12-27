import { apiClient } from "./api";

import type {
  PatientSummary,
  MRIImage,
  MRIImageListResponse,
  InferenceResult,
  CompareResult,
} from "../types/segmentation";

import type {
  SegmentationSavePayload,
  SegmentationRecord,
  SegmentationDetail,
  SegmentationUpdatePayload,
} from "../types/segmentationStorage";

import type {
  EvaluationRequest,
  EvaluationRecord,
} from "../types/segmentationApi";

/* =========================================================
   DATASET PROVENANCE TYPES
========================================================= */

export interface DatasetProvenanceOption {
  id: string;
  dataset_id: string;
  dataset_name: string;
  dataset_version_id: string;
  version_number: number;
  image_id: string;
  sha256: string | null;
  original_filename: string;
}

/* =========================================================
   PATIENT CREATE TYPES
========================================================= */

export interface PatientCreatePayload {
  subject_label: string;
  age?: number | null;
  notes?: string | null;
}

/* =========================================================
   RESPONSE NORMALIZATION
========================================================= */

function normalizeList<T>(data: unknown): T[] {
  if (Array.isArray(data)) {
    return data as T[];
  }

  if (data && typeof data === "object") {
    const object = data as Record<string, unknown>;

    for (const key of [
      "items",
      "data",
      "images",
      "patients",
      "results",
    ]) {
      if (Array.isArray(object[key])) {
        return object[key] as T[];
      }
    }
  }

  return [];
}

/* =========================================================
   PATIENT API
========================================================= */

export interface PatientUpdatePayload {
  subject_label?: string;
  age?: number | null;
  notes?: string | null;
}

/**
 * Mengambil daftar pasien sesuai hak akses.
 */
export async function getPatients(): Promise<PatientSummary[]> {
  const response = await apiClient.get<PatientSummary[]>(
    "/patients/",
  );

  return normalizeList<PatientSummary>(response.data);
}

/**
 * Mengambil detail satu pasien.
 */
export async function getPatientDetail(
  patientId: string,
): Promise<PatientSummary> {
  const response = await apiClient.get<PatientSummary>(
    `/patients/${encodeURIComponent(patientId)}`,
  );

  return response.data;
}

/**
 * Membuat pasien baru.
 */
export async function createPatient(
  payload: PatientCreatePayload,
): Promise<PatientSummary> {
  const response = await apiClient.post<PatientSummary>(
    "/patients/",
    payload,
  );

  return response.data;
}

/**
 * Memperbarui informasi pasien.
 */
export async function updatePatient(
  patientId: string,
  payload: PatientUpdatePayload,
): Promise<PatientSummary> {
  const response = await apiClient.patch<PatientSummary>(
    `/patients/${encodeURIComponent(patientId)}`,
    payload,
  );

  return response.data;
}

/**
 * Menghapus pasien.
 *
 * Jangan gunakan sebelum backend memastikan file MRI
 * dan seluruh data terkait dibersihkan dengan aman.
 */
export async function deletePatient(
  patientId: string,
): Promise<void> {
  await apiClient.delete(
    `/patients/${encodeURIComponent(patientId)}`,
  );
}

/* =========================================================
   MRI API
========================================================= */

/**
 * Mengambil seluruh MRI yang dimiliki oleh satu pasien.
 */
export async function getPatientMRI(
  patientId: string,
): Promise<MRIImage[]> {
  const response = await apiClient.get<MRIImageListResponse>(
    `/mri/patient/${encodeURIComponent(patientId)}`,
  );

  const payload: unknown = response.data;
  let records: MRIImage[];

  if (Array.isArray(payload)) {
    records = payload as MRIImage[];
  } else if (
    payload &&
    typeof payload === "object" &&
    Array.isArray((payload as Record<string, unknown>).items)
  ) {
    records = (payload as { items: MRIImage[] }).items;
  } else {
    throw new Error(
      "Format respons daftar MRI tidak sesuai kontrak API. Muat ulang halaman atau periksa backend.",
    );
  }

  // Keep the first occurrence of each database ID. Also collapse duplicate
  // uploads with identical content assigned to the same slice. The hash key
  // deliberately includes slice_number so equal image content on different
  // slices is not hidden. Records without a valid hash are deduplicated by ID.
  const seenIds = new Set<string>();
  const seenSliceHashes = new Set<string>();
  const unique: MRIImage[] = [];

  for (const image of records) {
    const id = typeof image?.id === "string" ? image.id.trim() : "";
    if (!id || seenIds.has(id)) continue;

    const hash =
      typeof image.sha256 === "string"
        ? image.sha256.trim().toLowerCase()
        : "";
    const slice = Number.isInteger(image.slice_number)
      ? String(image.slice_number)
      : "unknown";
    const contentKey = hash ? `${slice}:${hash}` : "";

    if (contentKey && seenSliceHashes.has(contentKey)) {
      seenIds.add(id);
      continue;
    }

    seenIds.add(id);
    if (contentKey) seenSliceHashes.add(contentKey);
    unique.push(image);
  }

  return unique;
}

/**
 * Mengambil preview MRI sebagai Blob.
 */
export async function getMRIImageBlob(
  imageId: string,
): Promise<Blob> {
  const response = await apiClient.get<Blob>(
    `/mri/${encodeURIComponent(imageId)}/preview`,
    {
      responseType: "blob",
    },
  );

  return response.data;
}

/* =========================================================
   AI INFERENCE API
========================================================= */

export async function runAttentionUNet(
  imageId: string,
): Promise<InferenceResult> {
  const response = await apiClient.post<InferenceResult>(
    `/ai/inference/attention-unet/${encodeURIComponent(imageId)}`,
  );

  return response.data;
}

export async function runYOLO11(
  imageId: string,
  confidence = 0.25,
): Promise<InferenceResult> {
  const response = await apiClient.post<InferenceResult>(
    `/ai/inference/yolo11/${encodeURIComponent(imageId)}`,
    null,
    {
      params: {
        confidence,
      },
    },
  );

  return response.data;
}

export async function runModelComparison(
  imageId: string,
  confidence = 0.25,
): Promise<CompareResult> {
  const response = await apiClient.post<CompareResult>(
    `/ai/inference/compare/${encodeURIComponent(imageId)}`,
    null,
    {
      params: {
        confidence,
      },
    },
  );

  return response.data;
}



/* =========================================================
   ASYNCHRONOUS INFERENCE JOB API
========================================================= */

export type InferenceProvider = "modal" | "kaggle";

export type RequestedInferenceModel =
  | "attention_unet"
  | "yolo11_seg"
  | "both"
  | "ensemble";

export interface InferenceJob {
  id: string;
  image_id: string;
  requested_model: RequestedInferenceModel;
  provider: InferenceProvider;
  confidence: number | null;
  attention_threshold: number | null;
  dataset_version_image_id?: string | null;
  status: "queued" | "running" | "completed" | "failed" | "cancelled" | string;
  progress: number;
  stage: string;
  result_ids: string[] | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export async function createInferenceJob(payload: {
  image_id: string;
  requested_model: RequestedInferenceModel;
  provider?: InferenceProvider;
  confidence?: number;
  attention_threshold?: number | null;
  dataset_version_image_id?: string | null;
}): Promise<InferenceJob> {
  const response = await apiClient.post<{ success: boolean; job: InferenceJob }>(
    "/ai/inference/jobs",
    payload,
    { timeout: 30000 },
  );
  return response.data.job;
}

export async function getInferenceJob(jobId: string): Promise<InferenceJob> {
  const response = await apiClient.get<{ success: boolean; job: InferenceJob }>(
    `/ai/inference/jobs/${encodeURIComponent(jobId)}`,
    { timeout: 15000 },
  );
  return response.data.job;
}

/* =========================================================
   AI MODEL STATUS
========================================================= */

export interface AIModelEntryStatus {
  loaded: boolean;
  loading: boolean;
  path?: string;
  error?: string | null;
}

export interface AIModelStatus {
  device: string;
  source: string;
  ready: boolean;
  execution_mode?: "in_process" | "dedicated_worker";
  note?: string;
  models: {
    attention_unet: AIModelEntryStatus;
    yolo11_seg: AIModelEntryStatus;
  };
}

export async function getAIModelStatus(): Promise<AIModelStatus> {
  const response = await apiClient.get<AIModelStatus>("/ai/models/status");
  return response.data;
}

export async function loadAIModels(): Promise<AIModelStatus> {
  const response = await apiClient.post<AIModelStatus>("/ai/models/load", null, {
    timeout: 300000,
  });
  return response.data;
}

/* =========================================================
   SEGMENTATION STORAGE API
========================================================= */

export async function saveSegmentationResult(
  payload: SegmentationSavePayload,
): Promise<SegmentationRecord> {
  const response = await apiClient.post<SegmentationRecord>(
    "/segmentation/results",
    payload,
  );

  return response.data;
}

export async function getSegmentationHistory(
  imageId: string,
): Promise<SegmentationRecord[]> {
  const response = await apiClient.get<SegmentationRecord[]>(
    `/segmentation/image/${encodeURIComponent(imageId)}`,
  );

  return normalizeList<SegmentationRecord>(response.data);
}

export async function getSegmentationDetail(
  resultId: string,
): Promise<SegmentationDetail> {
  const response = await apiClient.get<SegmentationDetail>(
    `/segmentation/results/${encodeURIComponent(resultId)}`,
  );

  return response.data;
}

export async function updateSegmentationResult(
  resultId: string,
  payload: SegmentationUpdatePayload,
): Promise<SegmentationRecord> {
  const response = await apiClient.put<SegmentationRecord>(
    `/segmentation/results/${encodeURIComponent(resultId)}`,
    payload,
  );

  return response.data;
}

export interface SegmentationDeleteResponse {
  success: boolean;
  storage_cleanup_warning?: boolean;
  deleted_mask_objects?: number;
  failed_mask_objects?: number;
  message?: string;
}

/** Delete a segmentation record and every stored mask version. */
export async function deleteSegmentationResult(
  resultId: string,
): Promise<SegmentationDeleteResponse> {
  const response = await apiClient.delete<SegmentationDeleteResponse>(
    `/segmentation/results/${encodeURIComponent(resultId)}`,
  );
  return response.data;
}

/* =========================================================
   DATASET PROVENANCE API
========================================================= */

/**
 * Mengambil daftar snapshot dataset yang memuat MRI tertentu.
 *
 * Akses data mengikuti permission backend.
 */
export async function getDatasetProvenanceOptions(
  imageId: string,
): Promise<DatasetProvenanceOption[]> {
  const response = await apiClient.get<DatasetProvenanceOption[]>(
    `/datasets/image/${encodeURIComponent(imageId)}/provenance-options`,
  );

  return normalizeList<DatasetProvenanceOption>(response.data);
}

/* =========================================================
   EVALUATION API
========================================================= */

/**
 * Membuat evaluasi terhadap satu atau dua prediksi
 * menggunakan satu ground truth.
 */
export async function createEvaluation(
  payload: EvaluationRequest,
): Promise<EvaluationRecord> {
  const response = await apiClient.post<EvaluationRecord>(
    "/evaluation/",
    payload,
  );

  return response.data;
}

/**
 * Mengambil seluruh riwayat evaluasi untuk satu MRI.
 */
export async function getImageEvaluations(
  imageId: string,
): Promise<EvaluationRecord[]> {
  const response = await apiClient.get<EvaluationRecord[]>(
    `/evaluation/image/${encodeURIComponent(imageId)}`,
  );

  return normalizeList<EvaluationRecord>(response.data);
}

/**
 * Mengambil detail satu snapshot evaluasi.
 */
export async function getEvaluationDetail(
  evaluationId: string,
): Promise<EvaluationRecord> {
  const response = await apiClient.get<EvaluationRecord>(
    `/evaluation/${encodeURIComponent(evaluationId)}`,
  );

  return response.data;
}
