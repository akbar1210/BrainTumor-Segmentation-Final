import type { ModelName } from "./segmentation";

export interface EvaluationRequest {
  image_id: string;
  ground_truth_result_id: string;
  prediction_result_ids: string[];
}

export interface ClassEvaluationMetric {
  class_id: number;
  class_name: string;
  dice: number | null;
  iou: number | null;
  precision: number | null;
  recall: number | null;
  specificity: number | null;
  true_positive: number;
  false_positive: number;
  false_negative: number;
  true_negative: number;
  ground_truth_pixels: number;
  predicted_pixels: number;
}

export interface EvaluationMetrics {
  success: boolean;
  evaluation_type: string;
  image: {
    width: number;
    height: number;
  };
  class_mapping: Record<string, string>;
  class_metrics: ClassEvaluationMetric[];
  macro_average: Record<string, number | null>;
  micro_average: Record<string, number | null>;
  pixel_accuracy: number | null;
  correct_pixels: number;
  incorrect_pixels: number;
  confusion_matrix: Record<string, unknown>;
}

export interface EvaluationPredictionInfo {
  result_id: string;
  model_name: ModelName;
  result_type: string;
  version: number;
  inference_time_ms: number | null;
  confidence: number | null;
}

export interface SingleModelEvaluation {
  success: boolean;
  image_id: string;
  ground_truth: {
    result_id: string;
    model_name: string;
    result_type: string;
    version: number;
  };
  prediction: EvaluationPredictionInfo;
  metrics: EvaluationMetrics;
}

export interface EvaluationData {
  success: boolean;
  evaluation_type: string;
  image_id: string;
  ground_truth_result_id: string;
  models: Partial<Record<ModelName, SingleModelEvaluation>>;
  [key: string]: unknown;
}

export interface EvaluationRecord {
  id: string;
  image_id: string;
  created_by_id: string | null;
  ground_truth_result_id: string | null;
  ground_truth_version: number;
  evaluation_data: EvaluationData;
  created_at: string;
}

export interface ConfusionMatrixData {
  labels?: string[];
  matrix?: number[][];
  [key: string]: unknown;
}