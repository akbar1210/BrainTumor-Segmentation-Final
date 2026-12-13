
export type ReportFormat = "pdf" | "csv";

export interface ReportExportRecord {
  id: string;
  evaluation_result_id: string;
  created_by_id: string | null;
  file_format: ReportFormat;
  file_name: string;
  created_at: string;
}

export interface ReportEvaluationRecord {
  id: string;
  image_id: string;
  created_by_id: string | null;
  ground_truth_result_id: string | null;
  ground_truth_version: number;
  evaluation_data: {
    success?: boolean;
    evaluation_type?: string;
    image_id?: string;
    models?: Record<string, unknown>;
  };
  created_at: string;
}
