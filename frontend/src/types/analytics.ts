
export type AnalyticsMetricName =
  | "dice"
  | "iou"
  | "precision"
  | "recall"
  | "hausdorff_distance"
  | "hd95";

export interface ClassAnalyticsSummary {
  class_id: number;
  class_name: string;
  evaluation_count: number;

  avg_dice: number | null;
  avg_iou: number | null;
  avg_precision: number | null;
  avg_recall: number | null;

  avg_hausdorff_distance: number | null;
  avg_hd95: number | null;
}

export interface ModelAnalyticsSummary {
  evaluation_count: number;
  image_count: number;

  avg_dice: number | null;
  avg_iou: number | null;
  avg_precision: number | null;
  avg_recall: number | null;

  avg_hausdorff_distance: number | null;
  avg_hd95: number | null;
  distance_unit: string;

  avg_inference_time_ms: number | null;
  min_inference_time_ms: number | null;
  max_inference_time_ms: number | null;
  inference_time_sample_count: number;

  classes: ClassAnalyticsSummary[];
}

export interface AnalyticsSummary {
  total_evaluations: number;
  total_model_evaluations: number;
  total_images_evaluated: number;

  start_date: string | null;
  end_date: string | null;

  models: {
    attention_unet: ModelAnalyticsSummary;
    yolo11_seg: ModelAnalyticsSummary;
  };
}

export interface AnalyticsFilters {
  start_date?: string;
  end_date?: string;
}
