
import type { User } from "./auth";

export type AdminRole =
  | "admin"
  | "researcher"
  | "examiner"
  | "annotator"
  | "viewer";

export type AssignmentRole = "annotator" | "viewer";

/**
 * User response dari endpoint administrasi.
 * Backend mengembalikan created_at pada UserResponse.
 */
export type AdminUser = User & {
  created_at: string;
};

/**
 * Payload pembuatan pengguna.
 */
export interface CreateAdminUserPayload {
  email: string;
  full_name: string;
  password: string;
  role: AdminRole;
}

/**
 * Payload perubahan data pengguna.
 * Semua field bersifat opsional karena backend menggunakan
 * model_dump(exclude_unset=True).
 */
export interface UpdateAdminUserPayload {
  full_name?: string;
  role?: AdminRole;
  is_active?: boolean;
}

/**
 * Data assignment sesuai AssignmentResponse backend.
 */
export interface AdminAssignment {
  id: string;
  patient_id: string;
  user_id: string;
  assigned_by_id: string | null;
  access_role: AssignmentRole;
  created_at: string;
}

/**
 * Payload membuat atau memperbarui assignment.
 */
export interface CreateAssignmentPayload {
  patient_id: string;
  user_id: string;
  access_role: AssignmentRole;
}
