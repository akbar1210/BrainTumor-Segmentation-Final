
import { apiClient } from "./api";

import type {
  AnalyticsFilters,
  AnalyticsSummary,
} from "../types/analytics";

export async function getAnalyticsSummary(
  filters: AnalyticsFilters = {},
): Promise<AnalyticsSummary> {
  const response = await apiClient.get<AnalyticsSummary>(
    "/analytics/summary",
    {
      params: {
        ...(filters.start_date
          ? { start_date: filters.start_date }
          : {}),
        ...(filters.end_date
          ? { end_date: filters.end_date }
          : {}),
      },
    },
  );

  return response.data;
}
