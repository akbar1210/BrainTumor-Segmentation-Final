
export type ExperimentStatus =
  | "draft"
  | "running"
  | "completed"
  | "archived";

export type ExperimentModel =
  | "attention_unet"
  | "yolo11_seg"
  | "manual"
  | "combined";

export interface ExperimentRun {
  id: string;
  experiment_id: string;
  image_id: string | null;
  segmentation_result_id: string | null;
  evaluation_result_id: string | null;
  status: string;
  parameters_snapshot: Record<string, unknown>;
  metrics_snapshot: Record<string, unknown>;
  inference_time_ms: number | null;
  notes: string | null;
  created_by_id: string | null;
  created_at: string;
}

export interface Experiment {
  id: string;
  name: string;
  description: string | null;
  objective: string | null;
  status: ExperimentStatus;
  model_name: ExperimentModel;
  model_version: string | null;
  model_registry_id: string | null;
  dataset_version_id: string | null;
  model_config: Record<string, unknown>;
  preprocessing_config: Record<string, unknown>;
  inference_config: Record<string, unknown>;
  random_seed: number | null;
  notes: string | null;
  created_by_id: string | null;
  created_at: string;
  updated_at: string;
  runs: ExperimentRun[];
}

export interface ExperimentCreatePayload {
  name: string;
  description?: string;
  objective?: string;
  status?: ExperimentStatus;
  model_name: ExperimentModel;
  model_version?: string;
  model_registry_id?: string;
  dataset_version_id?: string;
  model_config?: Record<string, unknown>;
  preprocessing_config?: Record<string, unknown>;
  inference_config?: Record<string, unknown>;
  random_seed?: number;
  notes?: string;
}
