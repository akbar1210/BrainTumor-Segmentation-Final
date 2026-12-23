
export type StoredSegmentationModel =
  | "attention_unet"
  | "yolo11_seg"
  | "manual"
  | "combined";

export type StoredSegmentationType =
  | "prediction"
  | "manual"
  | "edited";

export type SegmentationLabelSchema =
  | "with_background"
  | "without_background"
  | "binary_foreground";

/**
 * Pemetaan ID kelas semantic mask.
 *
 * 0 = Background
 * 1 = Glioma
 * 2 = Meningioma
 * 3 = Pituitary
 */
export interface SegmentationClassMapping {
  "0"?: string;
  "1"?: string;
  "2"?: string;
  "3"?: string;
}

/**
 * Metadata parameter inference dan anotasi.
 */
export interface SegmentationParameters {
  label_schema?: SegmentationLabelSchema;

  source_label_schema?: SegmentationLabelSchema;

  num_classes?: number;

  class_mapping?: SegmentationClassMapping;

  confidence?: number;

  brush_size?: number;

  opacity?: number;

  /** Pairing identity persisted by the asynchronous inference worker. */
  inference_job_id?: string;

  /** Actual model key for this stored prediction. */
  model_key?: "attention_unet" | "yolo11_seg" | "combined";

  requested_model?: string;

  /** Inference parameters, not the measured detection confidence. */
  confidence_threshold?: number | null;
  attention_threshold?: number | null;

  /** Actual mask schema emitted by the model adapter. */
  mask_label_schema?:
    | "with_background"
    | "without_background"
    | "binary_foreground";

  /** Per-instance YOLO metadata stored by the worker. */
  instances?: Array<{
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
  }>;

  [key: string]: unknown;
}

/**
 * Payload untuk menyimpan hasil segmentasi baru.
 */
export interface SegmentationSavePayload {
  image_id: string;

  /**
   * ID DatasetVersionImage yang dipilih sebagai
   * sumber provenance segmentasi.
   *
   * Null atau tidak diisi berarti segmentasi tidak
   * dikaitkan dengan snapshot dataset tertentu.
   */
  dataset_version_image_id?: string | null;

  model_name: StoredSegmentationModel;

  result_type: StoredSegmentationType;

  mask_png_base64: string;

  class_statistics?: Record<string, unknown>;

  parameters?: SegmentationParameters;

  inference_time_ms?: number | null;

  confidence?: number | null;
}

/**
 * Informasi ringkas hasil segmentasi.
 */
export interface SegmentationRecord {
  id: string;

  image_id: string;

  created_by_id: string | null;

  model_name: StoredSegmentationModel;

  result_type: StoredSegmentationType;

  class_statistics: Record<string, unknown> | null;

  parameters: SegmentationParameters | null;

  inference_time_ms: number | null;

  confidence: number | null;

  version: number;

  created_at: string;

  updated_at: string;
}

/**
 * Detail hasil segmentasi termasuk semantic mask.
 */
export interface SegmentationDetail
  extends SegmentationRecord {
  mask_png_base64: string;
}

/**
 * Payload untuk memperbarui hasil anotasi.
 *
 * Dataset provenance tidak dikirim dari frontend
 * karena backend mempertahankan provenance asli.
 */
export interface SegmentationUpdatePayload {
  mask_png_base64: string;

  class_statistics?: Record<string, unknown>;

  parameters?: SegmentationParameters;
}
