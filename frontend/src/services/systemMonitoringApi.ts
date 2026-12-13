
import { apiClient } from "./api";


export interface MonitoringBackend {
  status: string;
  application: string;
}

export interface MonitoringDatabase {
  status: string;
  latency_ms: number | null;
  error: string | null;
}

export interface MonitoringModel {
  loaded: boolean;
  path: string | null;
  error: string | null;
}

export interface MonitoringModels {
  device: string;
  attention_unet: MonitoringModel;
  yolo11_seg: MonitoringModel;
}

export interface MonitoringSystem {
  cpu_percent: number | null;
  memory_percent: number | null;
  memory_used_mb: number | null;
  memory_total_mb: number | null;
  process_memory_mb: number | null;
  process_cpu_percent: number | null;
  status: string;
  error?: string;
}

export interface MonitoringRequests {
  total_requests: number;
  successful_requests: number;
  failed_requests: number;
  inference_requests: number;
  average_duration_ms: number;
  last_request_at: string | null;
  error_count: number;
}

export interface MonitoringInferenceQueue {
  status: string;
  queued: number | null;
  running: number | null;
  completed: number | null;
  failed: number | null;
  cancelled: number | null;
  oldest_queued_seconds: number | null;
  worker_liveness: "not_exposed" | string;
  error: string | null;
}

export interface MonitoringOverview {
  generated_at: string;
  backend: MonitoringBackend;
  database: MonitoringDatabase;
  models: MonitoringModels;
  system: MonitoringSystem;
  requests: MonitoringRequests;
  inference_queue: MonitoringInferenceQueue;
}

export interface MonitoringError {
  timestamp: string;
  message?: string;
  method?: string;
  path?: string;
  status_code?: number;
  duration_ms?: number;
}

export interface MonitoringErrorsResponse {
  items: MonitoringError[];
  total: number;
}


export const systemMonitoringApi = {
  getOverview: async (): Promise<MonitoringOverview> => {
    const response = await apiClient.get<MonitoringOverview>(
      "/monitoring/overview",
    );

    return response.data;
  },

  getErrors: async (
    limit = 20,
  ): Promise<MonitoringErrorsResponse> => {
    const response = await apiClient.get<MonitoringErrorsResponse>(
      "/monitoring/errors",
      {
        params: { limit },
      },
    );

    return response.data;
  },
};
