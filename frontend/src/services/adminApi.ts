
import { apiClient } from "./api";

import type {
  AdminAssignment,
  AdminUser,
  CreateAdminUserPayload,
  CreateAssignmentPayload,
  UpdateAdminUserPayload,
} from "../types/admin";

/* =========================================================
   USER MANAGEMENT
========================================================= */

/**
 * GET /api/admin/users
 *
 * Mengambil seluruh pengguna.
 * Hanya admin yang diizinkan backend.
 */
export async function getAdminUsers(): Promise<AdminUser[]> {
  const response = await apiClient.get<AdminUser[]>(
    "/admin/users",
  );

  return response.data;
}

/**
 * POST /api/admin/users
 *
 * Membuat akun pengguna baru.
 */
export async function createAdminUser(
  payload: CreateAdminUserPayload,
): Promise<AdminUser> {
  const response = await apiClient.post<AdminUser>(
    "/admin/users",
    payload,
  );

  return response.data;
}

/**
 * PATCH /api/admin/users/{user_id}
 *
 * Mengubah nama, role, atau status aktif pengguna.
 */
export async function updateAdminUser(
  userId: string,
  payload: UpdateAdminUserPayload,
): Promise<AdminUser> {
  const response = await apiClient.patch<AdminUser>(
    `/admin/users/${encodeURIComponent(userId)}`,
    payload,
  );

  return response.data;
}

/* =========================================================
   PATIENT ASSIGNMENT
========================================================= */

/**
 * GET /api/admin/assignments
 *
 * Mengambil seluruh assignment pasien.
 */
export async function getAdminAssignments(): Promise<
  AdminAssignment[]
> {
  const response = await apiClient.get<AdminAssignment[]>(
    "/admin/assignments",
  );

  return response.data;
}

/**
 * POST /api/admin/assignments
 *
 * Membuat atau memperbarui assignment.
 *
 * Ketentuan backend:
 * - access_role harus annotator atau viewer.
 * - access_role harus sama dengan role pengguna.
 * - Assignment yang sudah ada akan diperbarui.
 */
export async function createAdminAssignment(
  payload: CreateAssignmentPayload,
): Promise<AdminAssignment> {
  const response = await apiClient.post<AdminAssignment>(
    "/admin/assignments",
    payload,
  );

  return response.data;
}

/**
 * DELETE /api/admin/assignments/{assignment_id}
 *
 * Menghapus assignment.
 */
export async function deleteAdminAssignment(
  assignmentId: string,
): Promise<void> {
  await apiClient.delete(
    `/admin/assignments/${encodeURIComponent(assignmentId)}`,
  );
}
