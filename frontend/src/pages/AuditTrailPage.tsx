
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  Activity,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Clock3,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";

import { isAxiosError } from "axios";

import { getAuditLogs } from "../services/auditLogApi";
import { getAdminUsers } from "../services/adminApi";
import type { AdminUser } from "../types/admin";

import type {
  AuditLog,
  AuditLogPage,
} from "../types/auditLog";

import "./AuditTrailPage.css";


const PAGE_SIZE = 20;


function formatDate(value: string): string {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "-";
  }

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}


function formatLabel(value: string): string {
  return value
    .replaceAll(".", " ")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) =>
      character.toUpperCase()
    );
}


function getErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string") {
      return detail;
    }

    if (error.response?.status === 403) {
      return "Kamu tidak memiliki izin untuk melihat audit trail.";
    }

    if (error.response?.status === 401) {
      return "Sesi login berakhir. Silakan login kembali.";
    }

    return "Gagal mengambil data audit trail dari server.";
  }

  return "Terjadi kesalahan yang tidak diketahui.";
}


function DetailValue({
  value,
}: {
  value: unknown;
}) {
  if (value === null || value === undefined) {
    return <span className="audit-empty-value">-</span>;
  }

  if (typeof value === "object") {
    return (
      <pre className="audit-json">
        {JSON.stringify(value, null, 2)}
      </pre>
    );
  }

  return <span>{String(value)}</span>;
}


function AuditDetails({
  log,
}: {
  log: AuditLog;
}) {
  const [expanded, setExpanded] = useState(false);

  const details = log.details;

  if (!details || Object.keys(details).length === 0) {
    return (
      <span className="audit-empty-value">
        Tidak ada detail tambahan
      </span>
    );
  }

  return (
    <div className="audit-detail-container">
      <button
        type="button"
        className="audit-detail-toggle"
        onClick={() => setExpanded((current) => !current)}
        aria-expanded={expanded}
      >
        {expanded ? "Tutup detail" : "Lihat detail"}
      </button>

      {expanded && (
        <div className="audit-detail-content">
          {Object.entries(details).map(([key, value]) => (
            <div
              className="audit-detail-row"
              key={key}
            >
              <strong>{formatLabel(key)}</strong>
              <DetailValue value={value} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}


export default function AuditTrailPage() {
  const [data, setData] = useState<AuditLogPage>({
    items: [],
    total: 0,
    page: 1,
    page_size: PAGE_SIZE,
    total_pages: 0,
  });

  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const [entityType, setEntityType] = useState("");
  const [actorId, setActorId] = useState("");
  const [adminUsers, setAdminUsers] = useState<AdminUser[]>([]);
  const [loadingAdmins, setLoadingAdmins] = useState(true);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const loadAuditLogs = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const result = await getAuditLogs({
        page,
        page_size: PAGE_SIZE,
        action: action || undefined,
        entity_type: entityType || undefined,
        actor_id: actorId || undefined,
      });

      setData(result);
    } catch (requestError) {
      setError(getErrorMessage(requestError));
      setData({
        items: [],
        total: 0,
        page,
        page_size: PAGE_SIZE,
        total_pages: 0,
      });
    } finally {
      setLoading(false);
    }
  }, [
    page,
    action,
    entityType,
    actorId,
    refreshKey,
  ]);

  useEffect(() => {
    let active = true;
    async function loadAdmins() {
      setLoadingAdmins(true);
      try {
        const users = await getAdminUsers();
        if (active) setAdminUsers(users);
      } catch {
        if (active) setAdminUsers([]);
      } finally {
        if (active) setLoadingAdmins(false);
      }
    }
    void loadAdmins();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    void loadAuditLogs();
  }, [loadAuditLogs]);

  const totalPages = Math.max(
    data.total_pages,
    1,
  );

  const visibleRange = useMemo(() => {
    if (data.total === 0) {
      return {
        start: 0,
        end: 0,
      };
    }

    return {
      start: (page - 1) * PAGE_SIZE + 1,
      end: Math.min(
        page * PAGE_SIZE,
        data.total,
      ),
    };
  }, [page, data.total]);

  const handleFilter = () => {
    setPage(1);
  };

  const handleReset = () => {
    setAction("");
    setEntityType("");
    setActorId("");
    setPage(1);
  };

  const handleRefresh = () => {
    setRefreshKey((current) => current + 1);
  };

  const goToPage = (nextPage: number) => {
    setPage(
      Math.min(
        Math.max(nextPage, 1),
        totalPages,
      ),
    );
  };

  return (
    <main className="audit-page">
      <header className="audit-header">
        <div>
          <div className="audit-title-row">
            <ShieldCheck size={25} />
            <h1>Admin Audit Trail</h1>
          </div>

          <p>
            Riwayat aktivitas aktual dari pengelolaan pasien, MRI,
            preprocessing, inferensi, anotasi, evaluasi, dan administrasi.
          </p>
        </div>

        <button
          type="button"
          className="audit-refresh-button"
          onClick={handleRefresh}
          disabled={loading}
        >
          <RefreshCw
            size={16}
            className={loading ? "audit-spinning" : ""}
          />
          Refresh
        </button>
      </header>

      <section className="audit-stat-grid">
        <article className="audit-stat-card">
          <div className="audit-stat-icon">
            <Activity size={20} />
          </div>

          <div>
            <span>Total aktivitas</span>
            <strong>
              {data.total.toLocaleString("id-ID")}
            </strong>
          </div>
        </article>

        <article className="audit-stat-card">
          <div className="audit-stat-icon">
            <Clock3 size={20} />
          </div>

          <div>
            <span>Halaman aktif</span>
            <strong>
              {data.total_pages === 0
                ? 0
                : page}
              {" / "}
              {data.total_pages}
            </strong>
          </div>
        </article>
      </section>

      <section className="audit-filter-card">
        <div className="audit-section-heading">
          <div>
            <h2>Filter aktivitas</h2>
            <p>
              Saring berdasarkan tindakan, objek, atau akun admin terdaftar.
            </p>
          </div>
        </div>

        <div className="audit-filter-grid">
          <label>
            <span>Tindakan</span>
            <select
              value={action}
              onChange={(event) => {
                setAction(event.target.value);
                setPage(1);
              }}
            >
              <option value="">Semua tindakan</option>
              <option value="user.created">
                User Created
              </option>
              <option value="user.updated">
                User Updated
              </option>
              <option value="profile.updated">Profile Updated</option>
              <option value="profile.password_changed">Password Changed</option>
              <option value="assignment.created">
                Assignment Created
              </option>
              <option value="assignment.updated">
                Assignment Updated
              </option>
              <option value="assignment.deleted">
                Assignment Deleted
              </option>
              <option value="model_registry.created">Model Registry Created</option>
              <option value="model_registry.defaults_registered">Default Models Registered</option>
              <option value="model_registry.status_changed">Model Registry Status Changed</option>
              <option value="patient.created">Patient Created</option>
              <option value="patient.updated">Patient Updated</option>
              <option value="patient.deleted">Patient Deleted</option>
              <option value="mri.uploaded">MRI Uploaded</option>
              <option value="mri.preprocessed">MRI Preprocessed</option>
              <option value="inference.queued">Inference Queued</option>
              <option value="inference.completed">Inference Completed</option>
              <option value="inference.failed">Inference Failed</option>
              <option value="segmentation.prediction_created">Prediction Created</option>
              <option value="segmentation.annotation_created">Annotation Created</option>
              <option value="segmentation.annotation_updated">Annotation Updated</option>
              <option value="segmentation.deleted">Segmentation Deleted</option>
              <option value="evaluation.completed">Evaluation Completed</option>
            </select>
          </label>

          <label>
            <span>Jenis objek</span>
            <select
              value={entityType}
              onChange={(event) => {
                setEntityType(event.target.value);
                setPage(1);
              }}
            >
              <option value="">Semua objek</option>
              <option value="user">User</option>
              <option value="patient_assignment">
                Patient Assignment
              </option>
              <option value="model_registry">Model Registry</option>
              <option value="patient">Patient</option>
              <option value="mri_image">MRI Image</option>
              <option value="inference_job">Inference Job</option>
              <option value="segmentation_result">Segmentation Result</option>
              <option value="evaluation_result">Evaluation Result</option>
            </select>
          </label>

          <label className="audit-actor-filter">
            <span>Pengguna pelaku</span>
            <select
              value={actorId}
              onChange={(event) => {
                setActorId(event.target.value);
                setPage(1);
              }}
              disabled={loadingAdmins}
            >
              <option value="">Semua pengguna</option>
              {adminUsers.map((admin) => (
                <option key={admin.id} value={admin.id}>
                  {admin.full_name} ({admin.email})
                </option>
              ))}
            </select>
            {!loadingAdmins && adminUsers.length === 0 && (
              <small className="audit-empty-value">Tidak ada pengguna terdaftar atau daftar pengguna tidak dapat dimuat.</small>
            )}
          </label>

          <div className="audit-filter-actions">
            <button
              type="button"
              onClick={handleFilter}
              disabled={loading}
            >
              <Search size={15} />
              Terapkan
            </button>

            <button
              type="button"
              className="audit-reset-button"
              onClick={handleReset}
            >
              Reset
            </button>
          </div>
        </div>
      </section>

      {error && (
        <div className="audit-error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <section className="audit-table-card">
        <div className="audit-section-heading">
          <div>
            <h2>Riwayat aktivitas</h2>
            <p>
              Menampilkan {visibleRange.start}–{visibleRange.end}
              {" dari "}
              {data.total.toLocaleString("id-ID")} aktivitas.
            </p>
          </div>
        </div>

        {loading ? (
          <div className="audit-loading">
            <RefreshCw
              size={22}
              className="audit-spinning"
            />
            <span>Memuat riwayat aktivitas...</span>
          </div>
        ) : data.items.length === 0 ? (
          <div className="audit-empty">
            <Activity size={30} />
            <strong>Belum ada aktivitas</strong>
            <span>
              Tidak ditemukan data sesuai filter yang dipilih.
            </span>
          </div>
        ) : (
          <>
            <div className="audit-table-wrapper">
              <table className="audit-table">
                <thead>
                  <tr>
                    <th>Waktu</th>
                    <th>Admin ID</th>
                    <th>Tindakan</th>
                    <th>Objek</th>
                    <th>Deskripsi</th>
                    <th>Detail</th>
                  </tr>
                </thead>

                <tbody>
                  {data.items.map((log) => (
                    <tr key={log.id}>
                      <td className="audit-date-cell">
                        {formatDate(log.created_at)}
                      </td>

                      <td>
                        <span
                          className="audit-id"
                          title={log.actor_id ?? "Admin tidak tersedia"}
                        >
                          {log.actor_id
                            ? `${log.actor_id.slice(0, 8)}...`
                            : "System / Unknown"}
                        </span>
                      </td>

                      <td>
                        <span className="audit-action-label">
                          {formatLabel(log.action)}
                        </span>
                      </td>

                      <td>
                        <div className="audit-entity-cell">
                          <strong>
                            {formatLabel(log.entity_type)}
                          </strong>
                          <span title={log.entity_id ?? ""}>
                            {log.entity_id
                              ? `${log.entity_id.slice(0, 8)}...`
                              : "-"}
                          </span>
                        </div>
                      </td>

                      <td className="audit-description-cell">
                        {log.description}
                      </td>

                      <td>
                        <AuditDetails log={log} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="audit-pagination">
              <span>
                Halaman {page} dari {totalPages}
              </span>

              <div>
                <button
                  type="button"
                  onClick={() => goToPage(page - 1)}
                  disabled={page <= 1}
                  aria-label="Halaman sebelumnya"
                >
                  <ChevronLeft size={17} />
                  Sebelumnya
                </button>

                <button
                  type="button"
                  onClick={() => goToPage(page + 1)}
                  disabled={page >= totalPages}
                  aria-label="Halaman berikutnya"
                >
                  Berikutnya
                  <ChevronRight size={17} />
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </main>
  );
}
