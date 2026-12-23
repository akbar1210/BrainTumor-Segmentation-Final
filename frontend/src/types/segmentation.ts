export type ModelName = "attention_unet" | "yolo11_seg" | "combined";

export type TumorClassId = 0 | 1 | 2 | 3;

export interface PatientSummary {
  id: string;
  full_name?: string;
  name?: string;
  patient_code?: string;
  subject_label?: string;
  medical_record_number?: string;
  age?: number | null;
  notes?: string | null;
  created_at?: string;
  updated_at?: string;
  [key: string]: unknown;
}

export interface MRIImage {
  id: string;
  patient_id?: string;
  file_name?: string;
  filename?: string;
  original_filename?: string;
  stored_filename?: string;
  file_path?: string;
  mime_type?: string;
  width?: number;
  height?: number;
  slice_number?: number;
  file_size?: number;
  sha256?: string | null;
  created_at?: string;
  [key: string]: unknown;
}

export interface MRIImageListResponse {
  items: MRIImage[];
  total: number;
}

export interface SegmentationClassInfo {
  class_id: TumorClassId;
  class_name: string;
  color: string;
}

export interface SegmentationMaskPayload {
  format?: "png" | "PNG";
  encoding?: "base64";
  data?: string;
  width: number;
  height: number;
  class_count?: 4;
  class_id_range?: [0, 3];
}

export interface InstanceMaskPayload {
  format?: "png" | "PNG";
  encoding?: "base64";
  data?: string;
  width?: number;
  height?: number;
}

export interface ClassStatistic {
  class_id?: number | TumorClassId;
  class_name?: string;
  name?: string;
  pixel_count?: number;
  pixels?: number;
  percentage?: number;
  area?: number;
  count?: number;
  yolo_class_id?: number;
  [key: string]: unknown;
}

export type ClassStatistics = ClassStatistic;

export interface BoundingBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface YOLOInstance {
  instance_id?: number;
  class_id?: number;
  application_class_id?: number;
  app_class_id?: TumorClassId;
  class_name?: string;
  confidence?: number;
  score?: number;
  pixel_count?: number;
  area_percentage?: number;
  bounding_box?: BoundingBox;
  box?: number[];
  bbox?: number[];
  mask?: InstanceMaskPayload | string;
  mask_png_base64?: string;
  mask_base64?: string;
  [key: string]: unknown;
}

export interface InferenceResult {
  success?: boolean;
  model?: string;
  model_key?: ModelName;
  model_name?: ModelName | string;
  inference_time_ms?: number;
  inference_time?: number;

  image?: {
    width: number;
    height: number;
  };

  image_width?: number;
  image_height?: number;
  width?: number;
  height?: number;

  mask?: SegmentationMaskPayload;
  probability_map?: { format?: string; encoding?: string; bit_depth?: number; data?: string; width?: number; height?: number };
  recommended_threshold?: number;

  mask_png_base64?: string;
  mask_base64?: string;
  semantic_mask_png_base64?: string;
  semantic_mask_base64?: string;

  classes?: ClassStatistic[] | SegmentationClassInfo[];
  class_statistics?: ClassStatistic[] | Record<string, unknown>;
  parameters?: Record<string, unknown>;
  stats?: ClassStatistic[];
  statistics?: ClassStatistic[];

  detected_classes?: string[] | number[];
  instances?: YOLOInstance[];
  instance_count?: number;
  class_mapping?: Record<string, string | number>;
  confidence?: number;
  has_foreground?: boolean;
  empty_mask_reason?: string | null;
  mask_label_schema?: "with_background" | "without_background" | "binary_foreground";
  diagnostics?: Record<string, unknown>;

  [key: string]: unknown;
}

export interface CompareResult {
  success?: boolean;
  mode?: "comparison" | string;
  source_image?: Record<string, unknown>;

  models?: Partial<Record<ModelName, InferenceResult>>;
  results?: Partial<Record<ModelName, InferenceResult>>;

  attention_unet?: InferenceResult;
  yolo11_seg?: InferenceResult;
  yolo11?: InferenceResult;

  total_inference_time_ms?: number;

  [key: string]: unknown;
}

export function getCompareModelResult(
  result: CompareResult | null | undefined,
  model: ModelName,
): InferenceResult | undefined {
  if (!result) {
    return undefined;
  }

  return (
    result.models?.[model] ??
    result.results?.[model] ??
    (model === "attention_unet"
      ? result.attention_unet
      : result.yolo11_seg ?? result.yolo11)
  );
}

export interface SegmentationHistoryItem {
  id: string;
  image_id: string;
  created_by_id?: string | null;

  model_name:
    | "attention_unet"
    | "yolo11_seg"
    | "combined"
    | "manual"
    | "combined";

  result_type: "prediction" | "manual" | "edited";

  class_statistics?: Record<string, unknown> | ClassStatistic[] | null;
  stats?: ClassStatistic[] | Record<string, unknown> | null;

  parameters?: Record<string, unknown> | null;
  params?: Record<string, unknown> | null;

  inference_time_ms?: number | null;
  confidence?: number | null;
  version?: number;

  created_at?: string;
  updated_at?: string;

  [key: string]: unknown;
}

export interface SegmentationHistoryDetail
  extends SegmentationHistoryItem {
  mask?: string;
  mask_base64?: string;
  mask_png_base64?: string;
  [key: string]: unknown;
}

/**
 * ID kelas menjadi indeks numerik.
 * TUMOR_CLASSES[1] menghasilkan "Glioma".
 */
export const TUMOR_CLASSES: Record<TumorClassId, string> = {
  0: "Background",
  1: "Glioma",
  2: "Meningioma",
  3: "Pituitary",
};

/**
 * Informasi lengkap untuk komponen yang membutuhkan
 * daftar kelas, warna, dan ID.
 */
export const TUMOR_CLASS_INFO: SegmentationClassInfo[] = [
  {
    class_id: 0,
    class_name: "Background",
    color: "#000000",
  },
  {
    class_id: 1,
    class_name: "Glioma",
    color: "#ef4444",
  },
  {
    class_id: 2,
    class_name: "Meningioma",
    color: "#3b82f6",
  },
  {
    class_id: 3,
    class_name: "Pituitary",
    color: "#22c55e",
  },
];

export const TUMOR_COLORS: Record<TumorClassId, string> = {
  0: "rgba(0, 0, 0, 0)",
  1: "rgba(239, 68, 68, 0.75)",
  2: "rgba(59, 130, 246, 0.75)",
  3: "rgba(34, 197, 94, 0.75)",
};

export const TUMOR_HEX_COLORS: Record<
  Exclude<TumorClassId, 0>,
  string
> = {
  1: "#ef4444",
  2: "#3b82f6",
  3: "#22c55e",
};

/**
 * YOLO native class IDs:
 * 0 = Glioma
 * 1 = Meningioma
 * 2 = Pituitary
 *
 * Application semantic mask:
 * 0 = Background
 * 1 = Glioma
 * 2 = Meningioma
 * 3 = Pituitary
 */
export const YOLO_TO_APP_CLASS: Record<
  0 | 1 | 2,
  TumorClassId
> = {
  0: 1,
  1: 2,
  2: 3,
};

export const APP_TO_YOLO_CLASS: Record<
  1 | 2 | 3,
  0 | 1 | 2
> = {
  1: 0,
  2: 1,
  3: 2,
};
