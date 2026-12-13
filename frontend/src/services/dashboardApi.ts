
import { apiClient } from "./api";

/* =========================================================
   DASHBOARD SUMMARY
========================================================= */

export interface DashboardSummary {
  role: "admin" | "researcher" | "examiner" | "annotator" | "viewer";
  role_description: string;
  total_patients: number;
  total_mri: number;
  total_segmentations: number;
}

/* =========================================================
   AI MODEL STATUS
========================================================= */

export interface AIModelStatusItem {
  loaded: boolean;
  path?: string;
  error?: string | null;
}

export interface AIModelStatus {
  device: string;
  source?: string;
  models: {
    attention_unet: AIModelStatusItem;
    yolo11_seg: AIModelStatusItem;
  };
}

/* =========================================================
   API HEALTH
========================================================= */

export interface APIHealth {
  status: string;
  message: string;
}

/* =========================================================
   DASHBOARD API
========================================================= */

export const dashboardApi = {
  getSummary: async (): Promise<DashboardSummary> => {
    const response = await apiClient.get<DashboardSummary>(
      "/dashboard/summary",
    );

    return response.data;
  },

  getModelStatus: async (): Promise<AIModelStatus> => {
    const response = await apiClient.get<AIModelStatus>(
      "/ai/models/status",
    );

    return response.data;
  },

  getHealth: async (): Promise<APIHealth> => {
    const response = await apiClient.get<APIHealth>(
      "/health/health",
    );

    return response.data;
  },
};
