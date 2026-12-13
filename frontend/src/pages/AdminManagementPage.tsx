
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import type { FormEvent } from "react";

import {
  Activity,
  AlertCircle,
  CheckCircle2,
  ClipboardList,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Shield,
  Trash2,
  UserCheck,
  Users,
  UserX,
} from "lucide-react";

import { isAxiosError } from "axios";

import { useAuth } from "../context/AuthContext";

import {
  getPatients,
} from "../services/segmentationApi";

import {
  createAdminAssignment,
  createAdminUser,
  deleteAdminAssignment,
  getAdminAssignments,
  getAdminUsers,
  updateAdminUser,
} from "../services/adminApi";

import type {
  AdminAssignment,
  AdminRole,
  AdminUser,
  AssignmentRole,
} from "../types/admin";

import type {
  PatientSummary,
} from "../types/segmentation";

import "./AdminManagementPage.css";

/* =========================================================
   CONSTANTS
========================================================= */

const USER_ROLES: AdminRole[] = [
  "admin",
  "researcher",
  "examiner",
  "annotator",
  "viewer",
];

const ASSIGNMENT_ROLES: AssignmentRole[] = [
  "annotator",
  "viewer",
];

type AdminTab = "users" | "assignments";

interface UserDraft {
  full_name: string;
  email: string;
  password: string;
  role: AdminRole;
}

interface AssignmentDraft {
  patient_id: string;
  user_id: string;
}

interface Notice {
  type: "success" | "error";
  message: string;
}

/* =========================================================
   HELPERS
========================================================= */

function getErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (Array.isArray(detail)) {
      return detail
        .map((item) => item.msg ?? "Input tidak valid")
        .join(", ");
    }

    if (error.response?.status === 401) {
      return "Sesi login berakhir. Silakan login kembali.";
    }

    if (error.response?.status === 403) {
      return "Anda tidak memiliki izin untuk melakukan tindakan ini.";
    }

    if (error.response?.status === 404) {
      return "Data yang diminta tidak ditemukan.";
    }

    if (error.response?.status === 409) {
      return "Email sudah digunakan oleh pengguna lain.";
    }

    return (
      error.message ||
      "Terjadi kesalahan ketika menghubungi server."
    );
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Terjadi kesalahan yang tidak diketahui.";
}

function formatDate(value?: string): string {
  if (!value) {
    return "-";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "-";
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function getPatientLabel(patient: PatientSummary): string {
  return (
    patient.subject_label ||
    patient.patient_code ||
    patient.full_name ||
    patient.name ||
    `Pasien ${patient.id.slice(0, 8)}`
  );
}

function getUserLabel(user: AdminUser): string {
  return user.full_name || user.email;
}

function getRoleLabel(role: string): string {
  const labels: Record<string, string> = {
    admin: "Administrator",
    researcher: "Researcher",
    examiner: "Examiner",
    annotator: "Annotator",
    viewer: "Viewer",
  };

  return labels[role] || role;
}

function getRoleDescription(role: AdminRole): string {
  const descriptions: Record<AdminRole, string> = {
    admin: "Akses administrasi dan seluruh data sistem.",
    researcher: "Mengelola data penelitian dan menjalankan inferensi.",
    examiner: "Mengelola workspace dan data milik sendiri sebagai penguji.",
    annotator: "Mengerjakan anotasi pada pasien yang ditugaskan.",
    viewer: "Melihat data pasien yang ditugaskan.",
  };

  return descriptions[role];
}

/* =========================================================
   MAIN COMPONENT
========================================================= */

export default function AdminManagementPage() {
  const { user: currentUser } = useAuth();

  const [activeTab, setActiveTab] =
    useState<AdminTab>("users");

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [assignments, setAssignments] =
    useState<AdminAssignment[]>([]);
  const [patients, setPatients] =
    useState<PatientSummary[]>([]);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [notice, setNotice] = useState<Notice | null>(null);

  const [userSearch, setUserSearch] = useState("");
  const [assignmentSearch, setAssignmentSearch] =
    useState("");

  const [showUserForm, setShowUserForm] = useState(false);
  const [showAssignmentForm, setShowAssignmentForm] =
    useState(false);

  const [userDraft, setUserDraft] = useState<UserDraft>({
    full_name: "",
    email: "",
    password: "",
    role: "researcher",
  });

  const [assignmentDraft, setAssignmentDraft] =
    useState<AssignmentDraft>({
      patient_id: "",
      user_id: "",
    });

  /* =======================================================
     ACCESS CONTROL
  ======================================================= */

  const isAdmin = currentUser?.role === "admin";

  /* =======================================================
     DATA LOADING
  ======================================================= */

  const loadData = useCallback(async () => {
    if (!isAdmin) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setNotice(null);

    try {
      const [
        usersData,
        assignmentsData,
        patientsData,
      ] = await Promise.all([
        getAdminUsers(),
        getAdminAssignments(),
        getPatients(),
      ]);

      setUsers(usersData);
      setAssignments(assignmentsData);
      setPatients(patientsData);
    } catch (error) {
      setNotice({
        type: "error",
        message: getErrorMessage(error),
      });
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  /* =======================================================
     DERIVED DATA
  ======================================================= */

  const activeUsers = useMemo(
    () => users.filter((item) => item.is_active),
    [users],
  );

  const inactiveUsers = useMemo(
    () => users.filter((item) => !item.is_active),
    [users],
  );

  const adminUsers = useMemo(
    () => activeUsers.filter((item) => item.role === "admin"),
    [activeUsers],
  );

  /**
   * Hanya annotator dan viewer aktif yang dapat menerima
   * assignment sesuai aturan backend.
   */
  const assignableUsers = useMemo(
    () =>
      users.filter(
        (item) =>
          item.is_active &&
          ASSIGNMENT_ROLES.includes(
            item.role as AssignmentRole,
          ),
      ),
    [users],
  );

  const filteredUsers = useMemo(() => {
    const keyword = userSearch.trim().toLowerCase();

    if (!keyword) {
      return users;
    }

    return users.filter((item) => {
      return (
        item.full_name.toLowerCase().includes(keyword) ||
        item.email.toLowerCase().includes(keyword) ||
        item.role.toLowerCase().includes(keyword)
      );
    });
  }, [users, userSearch]);

  const filteredAssignments = useMemo(() => {
    const keyword = assignmentSearch.trim().toLowerCase();

    if (!keyword) {
      return assignments;
    }

    return assignments.filter((assignment) => {
      const assignedUser = users.find(
        (item) => item.id === assignment.user_id,
      );

      const assignedPatient = patients.find(
        (item) => item.id === assignment.patient_id,
      );

      return (
        getUserLabel(assignedUser ?? {
          id: assignment.user_id,
          email: "",
          full_name: assignment.user_id,
          role: assignment.access_role,
          is_active: true,
          created_at: assignment.created_at,
        })
          .toLowerCase()
          .includes(keyword) ||
        getPatientLabel(assignedPatient ?? {
          id: assignment.patient_id,
          subject_label: assignment.patient_id,
        })
          .toLowerCase()
          .includes(keyword) ||
        assignment.access_role.toLowerCase().includes(keyword)
      );
    });
  }, [assignments, users, patients, assignmentSearch]);

  const selectedAssignmentUser = useMemo(
    () =>
      assignableUsers.find(
        (item) => item.id === assignmentDraft.user_id,
      ),
    [assignableUsers, assignmentDraft.user_id],
  );

  /* =======================================================
     NOTICE
  ======================================================= */

  function showSuccess(message: string) {
    setNotice({
      type: "success",
      message,
    });
  }

  function showError(error: unknown) {
    setNotice({
      type: "error",
      message: getErrorMessage(error),
    });
  }

  /* =======================================================
     CREATE USER
  ======================================================= */

  async function handleCreateUser(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (submitting) {
      return;
    }

    const fullName = userDraft.full_name.trim();
    const email = userDraft.email.trim().toLowerCase();

    if (fullName.length < 2) {
      setNotice({
        type: "error",
        message: "Nama pengguna minimal 2 karakter.",
      });
      return;
    }

    if (userDraft.password.length < 8) {
      setNotice({
        type: "error",
        message: "Password minimal 8 karakter.",
      });
      return;
    }

    setSubmitting(true);
    setNotice(null);

    try {
      await createAdminUser({
        full_name: fullName,
        email,
        password: userDraft.password,
        role: userDraft.role,
      });

      setUserDraft({
        full_name: "",
        email: "",
        password: "",
        role: "researcher",
      });

      setShowUserForm(false);

      await loadData();

      showSuccess("Pengguna berhasil dibuat.");
    } catch (error) {
      showError(error);
    } finally {
      setSubmitting(false);
    }
  }

  /* =======================================================
     UPDATE USER
  ======================================================= */

  async function handleUpdateUserRole(
    targetUser: AdminUser,
    newRole: AdminRole,
  ) {
    if (submitting || targetUser.role === newRole) {
      return;
    }

    if (
      targetUser.role === "admin" &&
      newRole !== "admin" &&
      adminUsers.length <= 1
    ) {
      setNotice({
        type: "error",
        message:
          "Role admin terakhir tidak dapat diturunkan.",
      });
      return;
    }

    const confirmed = window.confirm(
      `Ubah role ${targetUser.full_name} menjadi ${getRoleLabel(newRole)}?`,
    );

    if (!confirmed) {
      return;
    }

    setSubmitting(true);
    setNotice(null);

    try {
      await updateAdminUser(targetUser.id, {
        role: newRole,
      });

      await loadData();

      showSuccess(
        `Role ${targetUser.full_name} berhasil diperbarui.`,
      );
    } catch (error) {
      showError(error);
    } finally {
      setSubmitting(false);
    }
  }

  /* =======================================================
     UPDATE USER STATUS
  ======================================================= */

  async function handleToggleUserStatus(
    targetUser: AdminUser,
  ) {
    if (submitting) {
      return;
    }

    const nextStatus = !targetUser.is_active;

    if (
      targetUser.id === currentUser?.id &&
      !nextStatus
    ) {
      setNotice({
        type: "error",
        message:
          "Anda tidak dapat menonaktifkan akun sendiri.",
      });
      return;
    }

    if (
      targetUser.role === "admin" &&
      !nextStatus &&
      adminUsers.length <= 1
    ) {
      setNotice({
        type: "error",
        message:
          "Admin aktif terakhir tidak dapat dinonaktifkan.",
      });
      return;
    }

    const confirmed = window.confirm(
      nextStatus
        ? `Aktifkan akun ${targetUser.full_name}?`
        : `Nonaktifkan akun ${targetUser.full_name}?`,
    );

    if (!confirmed) {
      return;
    }

    setSubmitting(true);
    setNotice(null);

    try {
      await updateAdminUser(targetUser.id, {
        is_active: nextStatus,
      });

      await loadData();

      showSuccess(
        nextStatus
          ? "Akun berhasil diaktifkan."
          : "Akun berhasil dinonaktifkan.",
      );
    } catch (error) {
      showError(error);
    } finally {
      setSubmitting(false);
    }
  }

  /* =======================================================
     CREATE ASSIGNMENT
  ======================================================= */

  async function handleCreateAssignment(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (submitting) {
      return;
    }

    if (!assignmentDraft.patient_id) {
      setNotice({
        type: "error",
        message: "Pilih pasien terlebih dahulu.",
      });
      return;
    }

    const selectedUser = assignableUsers.find(
      (item) => item.id === assignmentDraft.user_id,
    );

    if (!selectedUser) {
      setNotice({
        type: "error",
        message:
          "Pilih pengguna annotator atau viewer yang aktif.",
      });
      return;
    }

    const accessRole = selectedUser.role as AssignmentRole;

    const existingAssignment = assignments.find(
      (item) =>
        item.patient_id === assignmentDraft.patient_id &&
        item.user_id === selectedUser.id,
    );

    const confirmed = window.confirm(
      existingAssignment
        ? "Assignment ini sudah tersedia. Perbarui assignment tersebut?"
        : `Tugaskan pasien kepada ${selectedUser.full_name}?`,
    );

    if (!confirmed) {
      return;
    }

    setSubmitting(true);
    setNotice(null);

    try {
      await createAdminAssignment({
        patient_id: assignmentDraft.patient_id,
        user_id: selectedUser.id,
        access_role: accessRole,
      });

      setAssignmentDraft({
        patient_id: "",
        user_id: "",
      });

      setShowAssignmentForm(false);

      await loadData();

      showSuccess(
        existingAssignment
          ? "Assignment berhasil diperbarui."
          : "Assignment berhasil dibuat.",
      );
    } catch (error) {
      showError(error);
    } finally {
      setSubmitting(false);
    }
  }

  /* =======================================================
     DELETE ASSIGNMENT
  ======================================================= */

  async function handleDeleteAssignment(
    assignment: AdminAssignment,
  ) {
    if (submitting) {
      return;
    }

    const confirmed = window.confirm(
      "Apakah Anda yakin ingin menghapus assignment ini?",
    );

    if (!confirmed) {
      return;
    }

    setSubmitting(true);
    setNotice(null);

    try {
      await deleteAdminAssignment(assignment.id);

      await loadData();

      showSuccess("Assignment berhasil dihapus.");
    } catch (error) {
      showError(error);
    } finally {
      setSubmitting(false);
    }
  }

  /* =======================================================
     ACCESS DENIED
  ======================================================= */

  if (!isAdmin) {
    return (
      <div className="admin-page">
        <div className="admin-empty-state">
          <Shield size={42} />

          <h2>Akses Ditolak</h2>

          <p>
            Halaman ini hanya dapat diakses oleh administrator.
          </p>
        </div>
      </div>
    );
  }

  /* =======================================================
     LOADING
  ======================================================= */

  if (loading) {
    return (
      <div className="admin-page">
        <div className="admin-loading">
          <Loader2 className="animate-spin" size={28} />

          <p>Memuat data administrasi...</p>
        </div>
      </div>
    );
  }

  /* =======================================================
     RENDER
  ======================================================= */

  return (
    <div className="admin-page">
      {/* HEADER */}

      <div className="page-header">
        <div>
          <div className="admin-heading-icon">
            <Shield size={22} />
          </div>

          <h1>User & Assignment Management</h1>

          <p>
            Kelola akun pengguna, role, status akun, dan
            penugasan pasien.
          </p>
        </div>

        <button
          type="button"
          className="secondary-button"
          onClick={() => void loadData()}
          disabled={submitting}
        >
          <RefreshCw size={16} />

          Refresh
        </button>
      </div>

      {/* NOTICE */}

      {notice && (
        <div
          className={`admin-notice ${notice.type}`}
          role="alert"
        >
          {notice.type === "success" ? (
            <CheckCircle2 size={18} />
          ) : (
            <AlertCircle size={18} />
          )}

          <span>{notice.message}</span>

          <button
            type="button"
            onClick={() => setNotice(null)}
            aria-label="Tutup pemberitahuan"
          >
            ×
          </button>
        </div>
      )}

      {/* STATISTICS */}

      <div className="dashboard-stats-grid">
        <div className="dashboard-stat-card">
          <div className="dashboard-stat-icon">
            <Users size={22} />
          </div>

          <div>
            <span>Total Pengguna</span>
            <strong>{users.length}</strong>
          </div>
        </div>

        <div className="dashboard-stat-card">
          <div className="dashboard-stat-icon">
            <UserCheck size={22} />
          </div>

          <div>
            <span>Pengguna Aktif</span>
            <strong>{activeUsers.length}</strong>
          </div>
        </div>

        <div className="dashboard-stat-card">
          <div className="dashboard-stat-icon">
            <UserX size={22} />
          </div>

          <div>
            <span>Pengguna Nonaktif</span>
            <strong>{inactiveUsers.length}</strong>
          </div>
        </div>

        <div className="dashboard-stat-card">
          <div className="dashboard-stat-icon">
            <ClipboardList size={22} />
          </div>

          <div>
            <span>Total Assignment</span>
            <strong>{assignments.length}</strong>
          </div>
        </div>
      </div>

      {/* TABS */}

      <div className="admin-tabs">
        <button
          type="button"
          className={
            activeTab === "users" ? "active" : ""
          }
          onClick={() => setActiveTab("users")}
        >
          <Users size={17} />

          Manajemen Pengguna

          <span>{users.length}</span>
        </button>

        <button
          type="button"
          className={
            activeTab === "assignments" ? "active" : ""
          }
          onClick={() => setActiveTab("assignments")}
        >
          <ClipboardList size={17} />

          Assignment Pasien

          <span>{assignments.length}</span>
        </button>
      </div>

      {/* =================================================
          USERS TAB
      ================================================= */}

      {activeTab === "users" && (
        <section className="admin-section">
          <div className="admin-section-header">
            <div>
              <h2>Daftar Pengguna</h2>

              <p>
                Kelola akun dan hak akses pengguna sistem.
              </p>
            </div>

            <button
              type="button"
              className="primary-button"
              onClick={() => {
                setShowUserForm((value) => !value);
                setNotice(null);
              }}
            >
              <Plus size={17} />

              Tambah Pengguna
            </button>
          </div>

          {/* CREATE USER FORM */}

          {showUserForm && (
            <form
              className="admin-form"
              onSubmit={handleCreateUser}
            >
              <h3>Buat Pengguna Baru</h3>

              <div className="admin-form-grid">
                <label>
                  Nama Lengkap

                  <input
                    type="text"
                    value={userDraft.full_name}
                    onChange={(event) =>
                      setUserDraft((previous) => ({
                        ...previous,
                        full_name: event.target.value,
                      }))
                    }
                    placeholder="Masukkan nama lengkap"
                    minLength={2}
                    maxLength={120}
                    required
                  />
                </label>

                <label>
                  Email

                  <input
                    type="email"
                    value={userDraft.email}
                    onChange={(event) =>
                      setUserDraft((previous) => ({
                        ...previous,
                        email: event.target.value,
                      }))
                    }
                    placeholder="nama@email.com"
                    required
                  />
                </label>

                <label>
                  Password

                  <input
                    type="password"
                    value={userDraft.password}
                    onChange={(event) =>
                      setUserDraft((previous) => ({
                        ...previous,
                        password: event.target.value,
                      }))
                    }
                    placeholder="Minimal 8 karakter"
                    minLength={8}
                    maxLength={128}
                    required
                  />
                </label>

                <label>
                  Role Pengguna

                  <select
                    value={userDraft.role}
                    onChange={(event) =>
                      setUserDraft((previous) => ({
                        ...previous,
                        role: event.target.value as AdminRole,
                      }))
                    }
                  >
                    {USER_ROLES.map((role) => (
                      <option key={role} value={role}>
                        {getRoleLabel(role)}
                      </option>
                    ))}
                  </select>

                  <small>
                    {getRoleDescription(userDraft.role)}
                  </small>
                </label>
              </div>

              <div className="admin-form-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setShowUserForm(false)}
                  disabled={submitting}
                >
                  Batal
                </button>

                <button
                  type="submit"
                  className="primary-button"
                  disabled={submitting}
                >
                  {submitting ? (
                    <Loader2
                      size={16}
                      className="animate-spin"
                    />
                  ) : (
                    <Plus size={16} />
                  )}

                  Buat Pengguna
                </button>
              </div>
            </form>
          )}

          {/* SEARCH */}

          <div className="admin-toolbar">
            <div className="admin-search">
              <Search size={17} />

              <input
                type="search"
                value={userSearch}
                onChange={(event) =>
                  setUserSearch(event.target.value)
                }
                placeholder="Cari nama, email, atau role..."
              />
            </div>

            <span>
              Menampilkan {filteredUsers.length} dari{" "}
              {users.length} pengguna
            </span>
          </div>

          {/* USER TABLE */}

          <div className="admin-table-wrapper">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Pengguna</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Tanggal Dibuat</th>
                  <th>Ubah Role</th>
                </tr>
              </thead>

              <tbody>
                {filteredUsers.length === 0 ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="admin-table-empty"
                    >
                      Tidak ada pengguna ditemukan.
                    </td>
                  </tr>
                ) : (
                  filteredUsers.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <div className="admin-user-cell">
                          <strong>{item.full_name}</strong>

                          <span>{item.email}</span>

                          {item.id === currentUser?.id && (
                            <small>Anda</small>
                          )}
                        </div>
                      </td>

                      <td>
                        <span className="admin-role-label">
                          {getRoleLabel(item.role)}
                        </span>
                      </td>

                      <td>
                        <label className="admin-status-control">
                          <input
                            type="checkbox"
                            checked={item.is_active}
                            disabled={
                              submitting ||
                              (
                                item.id === currentUser?.id &&
                                item.is_active
                              ) ||
                              (
                                item.role === "admin" &&
                                item.is_active &&
                                adminUsers.length <= 1
                              )
                            }
                            onChange={() =>
                              void handleToggleUserStatus(item)
                            }
                          />

                          <span>
                            {item.is_active
                              ? "Aktif"
                              : "Nonaktif"}
                          </span>
                        </label>
                      </td>

                      <td>{formatDate(item.created_at)}</td>

                      <td>
                        <select
                          value={item.role}
                          disabled={submitting}
                          onChange={(event) =>
                            void handleUpdateUserRole(
                              item,
                              event.target.value as AdminRole,
                            )
                          }
                        >
                          {USER_ROLES.map((role) => (
                            <option
                              key={role}
                              value={role}
                              disabled={
                                item.role === "admin" &&
                                role !== "admin" &&
                                adminUsers.length <= 1
                              }
                            >
                              {getRoleLabel(role)}
                            </option>
                          ))}
                        </select>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <p className="admin-helper-text">
            Perubahan role annotator/viewer akan memengaruhi
            assignment sesuai aturan backend. Pengguna admin
            terakhir tidak dapat dinonaktifkan atau diturunkan
            rolenya.
          </p>
        </section>
      )}

      {/* =================================================
          ASSIGNMENTS TAB
      ================================================= */}

      {activeTab === "assignments" && (
        <section className="admin-section">
          <div className="admin-section-header">
            <div>
              <h2>Assignment Pasien</h2>

              <p>
                Atur pasien yang dapat diakses annotator dan viewer.
              </p>
            </div>

            <button
              type="button"
              className="primary-button"
              onClick={() => {
                setShowAssignmentForm((value) => !value);
                setNotice(null);
              }}
              disabled={
                assignableUsers.length === 0 ||
                patients.length === 0
              }
            >
              <Plus size={17} />

              Tambah Assignment
            </button>
          </div>

          {/* ASSIGNMENT FORM */}

          {showAssignmentForm && (
            <form
              className="admin-form"
              onSubmit={handleCreateAssignment}
            >
              <h3>Buat Assignment Pasien</h3>

              <div className="admin-form-grid">
                <label>
                  Pilih Pasien

                  <select
                    value={assignmentDraft.patient_id}
                    onChange={(event) =>
                      setAssignmentDraft((previous) => ({
                        ...previous,
                        patient_id: event.target.value,
                      }))
                    }
                    required
                  >
                    <option value="">
                      Pilih pasien
                    </option>

                    {patients.map((patient) => (
                      <option
                        key={patient.id}
                        value={patient.id}
                      >
                        {getPatientLabel(patient)}
                      </option>
                    ))}
                  </select>
                </label>

                <label>
                  Pilih Pengguna

                  <select
                    value={assignmentDraft.user_id}
                    onChange={(event) =>
                      setAssignmentDraft((previous) => ({
                        ...previous,
                        user_id: event.target.value,
                      }))
                    }
                    required
                  >
                    <option value="">
                      Pilih annotator atau viewer
                    </option>

                    {assignableUsers.map((item) => (
                      <option
                        key={item.id}
                        value={item.id}
                      >
                        {item.full_name} —{" "}
                        {getRoleLabel(item.role)}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              {selectedAssignmentUser && (
                <div className="admin-assignment-info">
                  <Activity size={17} />

                  <div>
                    <strong>
                      {getRoleLabel(
                        selectedAssignmentUser.role,
                      )}
                    </strong>

                    <span>
                      Access role akan otomatis menggunakan role
                      pengguna yang dipilih.
                    </span>
                  </div>
                </div>
              )}

              <p className="admin-helper-text">
                Assignment hanya dapat diberikan kepada pengguna
                aktif dengan role annotator atau viewer.
              </p>

              <div className="admin-form-actions">
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() =>
                    setShowAssignmentForm(false)
                  }
                  disabled={submitting}
                >
                  Batal
                </button>

                <button
                  type="submit"
                  className="primary-button"
                  disabled={
                    submitting ||
                    !assignmentDraft.patient_id ||
                    !assignmentDraft.user_id
                  }
                >
                  {submitting ? (
                    <Loader2
                      size={16}
                      className="animate-spin"
                    />
                  ) : (
                    <Plus size={16} />
                  )}

                  Simpan Assignment
                </button>
              </div>
            </form>
          )}

          {/* ASSIGNMENT SEARCH */}

          <div className="admin-toolbar">
            <div className="admin-search">
              <Search size={17} />

              <input
                type="search"
                value={assignmentSearch}
                onChange={(event) =>
                  setAssignmentSearch(event.target.value)
                }
                placeholder="Cari pasien, pengguna, atau role..."
              />
            </div>

            <span>
              Menampilkan {filteredAssignments.length} dari{" "}
              {assignments.length} assignment
            </span>
          </div>

          {/* ASSIGNMENT TABLE */}

          <div className="admin-table-wrapper">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Pasien</th>
                  <th>Pengguna</th>
                  <th>Access Role</th>
                  <th>Ditugaskan Pada</th>
                  <th>Aksi</th>
                </tr>
              </thead>

              <tbody>
                {filteredAssignments.length === 0 ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="admin-table-empty"
                    >
                      Belum ada assignment yang sesuai.
                    </td>
                  </tr>
                ) : (
                  filteredAssignments.map((assignment) => {
                    const assignedUser = users.find(
                      (item) =>
                        item.id === assignment.user_id,
                    );

                    const assignedPatient = patients.find(
                      (item) =>
                        item.id === assignment.patient_id,
                    );

                    return (
                      <tr key={assignment.id}>
                        <td>
                          <div className="admin-user-cell">
                            <strong>
                              {assignedPatient
                                ? getPatientLabel(assignedPatient)
                                : "Pasien tidak ditemukan"}
                            </strong>

                            <small>
                              ID: {assignment.patient_id.slice(0, 8)}
                            </small>
                          </div>
                        </td>

                        <td>
                          <div className="admin-user-cell">
                            <strong>
                              {assignedUser
                                ? getUserLabel(assignedUser)
                                : "Pengguna tidak ditemukan"}
                            </strong>

                            <span>
                              {assignedUser?.email ?? "-"}
                            </span>

                            {assignedUser &&
                              !assignedUser.is_active && (
                                <small>
                                  Akun nonaktif
                                </small>
                              )}
                          </div>
                        </td>

                        <td>
                          <span className="admin-role-label">
                            {getRoleLabel(
                              assignment.access_role,
                            )}
                          </span>
                        </td>

                        <td>
                          {formatDate(assignment.created_at)}
                        </td>

                        <td>
                          <button
                            type="button"
                            className="danger-button"
                            onClick={() =>
                              void handleDeleteAssignment(
                                assignment,
                              )
                            }
                            disabled={submitting}
                            title="Hapus assignment"
                          >
                            <Trash2 size={16} />

                            Hapus
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          <p className="admin-helper-text">
            Jika assignment pasien dan pengguna yang sama sudah
            tersedia, backend akan memperbarui assignment tersebut
            alih-alih membuat duplikat.
          </p>
        </section>
      )}
    </div>
  );
}
