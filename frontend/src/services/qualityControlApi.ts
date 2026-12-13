
import { apiClient } from "./api";

import type {
  QualityReviewDecision,
  QualityReviewDetail,
  QualityReviewQueueItem,
  QualityReviewStatus,
  QualityReviewSummary,
} from "../types/qualityControl";


export async function getQualityReviews(
  status?: QualityReviewStatus | "all",
  search?: string,
): Promise<QualityReviewQueueItem[]> {
  const response = await apiClient.get<QualityReviewQueueItem[]>(
    "/quality/reviews",
    {
      params: {
        ...(status && status !== "all"
          ? { review_status: status }
          : {}),
        ...(search?.trim()
          ? { search: search.trim() }
          : {}),
      },
    },
  );

  return response.data;
}


export async function getQualityReviewSummary(): Promise<QualityReviewSummary> {
  const response = await apiClient.get<QualityReviewSummary>(
    "/quality/reviews/summary",
  );

  return response.data;
}


export async function getQualityReviewDetail(
  resultId: string,
): Promise<QualityReviewDetail> {
  const response = await apiClient.get<QualityReviewDetail>(
    `/quality/reviews/${encodeURIComponent(resultId)}`,
  );

  return response.data;
}


export async function submitQualityDecision(
  resultId: string,
  payload: QualityReviewDecision,
): Promise<QualityReviewDetail> {
  const response = await apiClient.post<QualityReviewDetail>(
    `/quality/reviews/${encodeURIComponent(resultId)}/decision`,
    payload,
  );

  return response.data;
}
