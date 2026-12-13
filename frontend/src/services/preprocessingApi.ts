
import { apiClient } from "./api";
import type { MRIImage } from "../types/segmentation";

// ============================================================
// TYPES
// ============================================================

export type PreprocessingProfile =
  | "research"
  | "attention_unet"
  | "yolo11_seg";

export type NormalizationMethod =
  | "none"
  | "minmax"
  | "zscore"
  | "percentile";

export type ContrastMethod =
  | "none"
  | "clahe";

export type DenoiseMethod =
  | "none"
  | "gaussian"
  | "median";

// ============================================================
// REQUEST PAYLOAD
// ============================================================

export interface MRI2DPreprocessingPayload {
  profile: PreprocessingProfile;
  normalization: NormalizationMethod;
  contrast: ContrastMethod;
  denoise: DenoiseMethod;
  grayscale: boolean;
  resize_width: number | null;
  resize_height: number | null;
  denoise_kernel_size: number;
}

// ============================================================
// RESPONSE METADATA
// ============================================================

export interface MRI2DPreprocessingMetadata {
  profile: PreprocessingProfile;

  original_width: number;
  original_height: number;

  processed_width: number;
  processed_height: number;

  channels: number;
  dtype: string;

  normalization?: string;
  contrast?: string;
  denoise?: string;
  grayscale?: boolean;
  denoise_kernel_size?: number;
  resize?: string;

  operations: string[];
  note: string;
}

// ============================================================
// PREVIEW RESPONSE
// ============================================================

export interface MRI2DPreprocessingResponse {
  success: boolean;
  image_id: string;
  original_filename: string;

  preview_format: "PNG";
  preview_encoding: "base64";
  preview_image_base64: string;

  metadata: MRI2DPreprocessingMetadata;

  source: {
    width: number;
    height: number;
    mime_type: string | null;
  };
}

// ============================================================
// DELETE RESPONSE
// ============================================================

export interface PreprocessingDeleteResponse {
  success: boolean;
  storage_cleanup_warning?: boolean;
  message?: string;
}

// ============================================================
// HELPERS
// ============================================================

/**
 * Validate and normalize MRI ID before sending API requests.
 */
function normalizeImageId(imageId: string): string {
  const normalized = imageId.trim();

  if (!normalized) {
    throw new Error("ID MRI tidak boleh kosong.");
  }

  return encodeURIComponent(normalized);
}

// ============================================================
// 1. CREATE PREPROCESSING PREVIEW
// ============================================================

/**
 * Membuat preview preprocessing tanpa mengubah MRI asli.
 *
 * Endpoint:
 * POST /ai/preprocessing/preview/{image_id}
 */
export async function createMRI2DPreprocessingPreview(
  imageId: string,
  payload: MRI2DPreprocessingPayload,
): Promise<MRI2DPreprocessingResponse> {
  const response =
    await apiClient.post<MRI2DPreprocessingResponse>(
      `/ai/preprocessing/preview/${normalizeImageId(imageId)}`,
      payload,
      {
        timeout: 60000,
      },
    );

  return response.data;
}

// ============================================================
// 2. SAVE PREPROCESSING RESULT
// ============================================================

/**
 * Menyimpan hasil preprocessing sebagai MRI baru.
 *
 * MRI sumber tidak dihapus atau ditimpa.
 *
 * Endpoint:
 * POST /ai/preprocessing/save/{image_id}
 */
export async function saveMRI2DPreprocessing(
  imageId: string,
  payload: MRI2DPreprocessingPayload,
): Promise<MRIImage> {
  const response = await apiClient.post<MRIImage>(
    `/ai/preprocessing/save/${normalizeImageId(imageId)}`,
    payload,
    {
      timeout: 120000,
    },
  );

  return response.data;
}

// ============================================================
// 3. GET PREPROCESSING HISTORY
// ============================================================

/**
 * Mengambil riwayat hasil preprocessing dari MRI sumber.
 *
 * Endpoint:
 * GET /ai/preprocessing/history/{image_id}
 */
export async function getMRI2DPreprocessingHistory(
  imageId: string,
): Promise<MRIImage[]> {
  const response = await apiClient.get<MRIImage[]>(
    `/ai/preprocessing/history/${normalizeImageId(imageId)}`,
    {
      timeout: 60000,
    },
  );

  return Array.isArray(response.data)
    ? response.data
    : [];
}

// ============================================================
// 4. DELETE PREPROCESSING RESULT
// ============================================================

/**
 * Menghapus hasil preprocessing.
 *
 * Backend wajib memeriksa dependensi sebelum menghapus.
 * MRI sumber tidak boleh ikut terhapus.
 *
 * Endpoint:
 * DELETE /ai/preprocessing/results/{processed_image_id}
 */
export async function deleteMRI2DPreprocessing(
  processedImageId: string,
): Promise<PreprocessingDeleteResponse> {
  const response =
    await apiClient.delete<PreprocessingDeleteResponse>(
      `/ai/preprocessing/results/${normalizeImageId(processedImageId)}`,
      {
        timeout: 60000,
      },
    );

  return response.data;
}
