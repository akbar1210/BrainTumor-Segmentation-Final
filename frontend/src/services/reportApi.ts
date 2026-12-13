
import { apiClient } from "./api";

import type {
  ReportExportRecord,
  ReportFormat,
} from "../types/report";


export async function downloadEvaluationReport(
  evaluationId: string,
  format: ReportFormat,
): Promise<void> {
  const response = await apiClient.get<Blob>(
    `/reports/evaluations/${encodeURIComponent(evaluationId)}/${format}`,
    {
      responseType: "blob",
    },
  );

  const blob = new Blob(
    [response.data],
    {
      type:
        format === "pdf"
          ? "application/pdf"
          : "text/csv;charset=utf-8",
    },
  );

  const url = window.URL.createObjectURL(blob);

  const link = document.createElement("a");

  link.href = url;
  link.download =
    `brain-tumor-evaluation-${evaluationId}.${format}`;

  document.body.appendChild(link);
  link.click();
  link.remove();

  window.URL.revokeObjectURL(url);
}


export async function getReportHistory(): Promise<
  ReportExportRecord[]
> {
  const response = await apiClient.get<
    ReportExportRecord[]
  >("/reports/history");

  return Array.isArray(response.data)
    ? response.data
    : [];
}
