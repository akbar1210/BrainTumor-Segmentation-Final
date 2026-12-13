
import { apiClient } from "./api";

import type {
  AuditLogPage,
  AuditLogParams,
} from "../types/auditLog";

/**
 * Retrieve audit logs with pagination and filters.
 *
 * Endpoint:
 * GET /admin/audit-logs
 */
export async function getAuditLogs(
  params: AuditLogParams,
): Promise<AuditLogPage> {
  const response = await apiClient.get<AuditLogPage>(
    "/admin/audit-logs",
    {
      params: {
        page: params.page ?? 1,
        page_size: params.page_size ?? 20,
        ...(params.action
          ? { action: params.action }
          : {}),
        ...(params.entity_type
          ? { entity_type: params.entity_type }
          : {}),
        ...(params.actor_id
          ? { actor_id: params.actor_id }
          : {}),
      },
    },
  );

  return response.data;
}
