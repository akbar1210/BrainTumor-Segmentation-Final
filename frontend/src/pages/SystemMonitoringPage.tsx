
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock3,
  Cpu,
  Database,
  HardDrive,
  RefreshCw,
  Server,
  ShieldAlert,
  Zap,
} from "lucide-react";

import {
  systemMonitoringApi,
} from "../services/systemMonitoringApi";

import type {
  MonitoringError,
  MonitoringOverview,
} from "../services/systemMonitoringApi";

import "./SystemMonitoringPage.css";


function formatNumber(
  value: number | null | undefined,
  digits = 1,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "N/A";
  }

  return value.toLocaleString("id-ID", {
    maximumFractionDigits: digits,
  });
}


function formatDate(
  value: string | null | undefined,
): string {
  if (!value) {
    return "Belum tersedia";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Tanggal tidak valid";
  }

  return date.toLocaleString("id-ID", {
    dateStyle: "medium",
    timeStyle: "medium",
  });
}


function getErrorMessage(error: unknown): string {
  if (
    typeof error === "object" &&
    error !== null &&
    "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: string;
          };
        };
      }
    ).response;

    return (
      response?.data?.detail ||
      "Gagal mengambil data monitoring."
    );
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "Terjadi kesalahan saat mengambil data.";
}


function StatusBadge({
  status,
}: {
  status: string;
}) {
  const normalized = status.toLowerCase();

  const isOnline = [
    "online",
    "available",
    "loaded",
    "healthy",
  ].includes(normalized);

  const isWarning = [
    "degraded",
    "warning",
  ].includes(normalized);

  return (
    <span
      className={`monitor-status ${
        isOnline
          ? "monitor-status-online"
          : isWarning
            ? "monitor-status-warning"
            : "monitor-status-offline"
      }`}
    >
      <span className="monitor-status-dot" />
      {status}
    </span>
  );
}


function MetricCard({
  icon: Icon,
  label,
  value,
  description,
}: {
  icon: typeof Activity;
  label: string;
  value: string;
  description: string;
}) {
  return (
    <article className="monitor-metric-card">
      <div className="monitor-metric-icon">
        <Icon size={20} />
      </div>

      <div className="monitor-metric-content">
        <span>{label}</span>
        <strong>{value}</strong>
        <small>{description}</small>
      </div>
    </article>
  );
}


function UsageBar({
  label,
  value,
  description,
}: {
  label: string;
  value: number | null;
  description: string;
}) {
  const safeValue =
    value === null || !Number.isFinite(value)
      ? 0
      : Math.max(0, Math.min(100, value));

  return (
    <div className="monitor-usage">
      <div className="monitor-usage-heading">
        <div>
          <strong>{label}</strong>
          <span>{description}</span>
        </div>

        <strong>
          {value === null
            ? "N/A"
            : `${formatNumber(value)}%`}
        </strong>
      </div>

      <div
        className="monitor-progress-track"
        role="progressbar"
        aria-label={label}
        aria-valuenow={value ?? 0}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span
          className="monitor-progress-fill"
          style={{
            width: `${safeValue}%`,
          }}
        />
      </div>
    </div>
  );
}


function ModelStatusCard({
  name,
  model,
  description,
}: {
  name: string;
  model: {
    loaded: boolean;
    path: string | null;
    error: string | null;
  };
  description: string;
}) {
  return (
    <article className="monitor-model-card">
      <div className="monitor-model-heading">
        <div>
          <h3>{name}</h3>
          <p>{description}</p>
        </div>

        <StatusBadge
          status={model.loaded ? "Loaded" : "Offline"}
        />
      </div>

      <div className="monitor-model-details">
        <span>Model file</span>

        <code>
          {model.path || "Path tidak tersedia"}
        </code>
      </div>

      {model.error && (
        <div className="monitor-model-error">
          <AlertTriangle size={15} />
          <span>{model.error}</span>
        </div>
      )}
    </article>
  );
}


function ErrorTable({
  errors,
}: {
  errors: MonitoringError[];
}) {
  if (errors.length === 0) {
    return (
      <div className="monitor-empty">
        <CheckCircle2 size={27} />

        <strong>Belum ada error tercatat</strong>

        <span>
          Tidak ada error pada riwayat monitoring
          yang tersimpan.
        </span>
      </div>
    );
  }

  return (
    <div className="monitor-table-wrapper">
      <table className="monitor-table">
        <thead>
          <tr>
            <th>Waktu</th>
            <th>Method</th>
            <th>Endpoint</th>
            <th>Status</th>
            <th>Durasi</th>
            <th>Pesan</th>
          </tr>
        </thead>

        <tbody>
          {errors.map((error, index) => (
            <tr key={`${error.timestamp}-${index}`}>
              <td>{formatDate(error.timestamp)}</td>

              <td>
                <span className="monitor-method">
                  {error.method || "-"}
                </span>
              </td>

              <td>
                <code>{error.path || "-"}</code>
              </td>

              <td>
                <span className="monitor-error-code">
                  {error.status_code ?? "-"}
                </span>
              </td>

              <td>
                {error.duration_ms !== undefined
                  ? `${formatNumber(error.duration_ms)} ms`
                  : "-"}
              </td>

              <td className="monitor-error-message">
                {error.message ||
                  (error.status_code
                    ? `HTTP ${error.status_code}`
                    : "-")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


export default function SystemMonitoringPage() {
  const [overview, setOverview] =
    useState<MonitoringOverview | null>(null);

  const [errors, setErrors] =
    useState<MonitoringError[]>([]);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const [errorMessage, setErrorMessage] =
    useState<string | null>(null);


  const refreshMonitoring = useCallback(
    async (showLoading = false) => {
      if (showLoading) {
        setLoading(true);
      } else {
        setRefreshing(true);
      }

      setErrorMessage(null);

      try {
        const [overviewData, errorData] =
          await Promise.all([
            systemMonitoringApi.getOverview(),
            systemMonitoringApi.getErrors(20),
          ]);

        setOverview(overviewData);
        setErrors(errorData.items);
      } catch (error) {
        setErrorMessage(getErrorMessage(error));
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [],
  );


  useEffect(() => {
    void refreshMonitoring(true);

    const interval = window.setInterval(() => {
      void refreshMonitoring(false);
    }, 30000);

    return () => {
      window.clearInterval(interval);
    };
  }, [refreshMonitoring]);


  if (loading && !overview) {
    return (
      <main className="system-monitoring-page">
        <div className="monitor-loading">
          <RefreshCw
            size={28}
            className="monitor-spin"
          />

          <strong>
            Memuat system monitoring...
          </strong>

          <span>
            Mengambil status backend, database,
            model AI, dan resource sistem.
          </span>
        </div>
      </main>
    );
  }


  return (
    <main className="system-monitoring-page">

      {/* PAGE HEADER */}
      <header className="monitor-page-heading">
        <div>
          <div className="monitor-eyebrow">
            ADMINISTRATION / SYSTEM
          </div>

          <h1>System Monitoring</h1>

          <p>
            Pantau kondisi backend, database,
            model AI, performa, dan error aplikasi.
          </p>
        </div>

        <button
          type="button"
          className="monitor-refresh-button"
          onClick={() => {
            void refreshMonitoring(false);
          }}
          disabled={refreshing}
        >
          <RefreshCw
            size={17}
            className={
              refreshing ? "monitor-spin" : ""
            }
          />

          {refreshing ? "Refreshing..." : "Refresh"}
        </button>
      </header>


      {/* ERROR ALERT */}
      {errorMessage && (
        <div className="monitor-alert">
          <ShieldAlert size={19} />

          <div>
            <strong>Monitoring request gagal</strong>
            <span>{errorMessage}</span>
          </div>

          <button
            type="button"
            onClick={() => {
              void refreshMonitoring(false);
            }}
          >
            Coba lagi
          </button>
        </div>
      )}


      {/* EMPTY STATE */}
      {!overview ? (
        <section className="monitor-panel monitor-no-data">
          <AlertTriangle size={28} />

          <h2>Data monitoring belum tersedia</h2>

          <p>
            Pastikan backend berjalan dan akun yang
            digunakan memiliki role admin.
          </p>

          <button
            type="button"
            className="monitor-refresh-button"
            onClick={() => {
              void refreshMonitoring(false);
            }}
          >
            <RefreshCw size={16} />
            Coba lagi
          </button>
        </section>
      ) : (
        <>
          {/* SYSTEM OVERVIEW */}
          <section className="monitor-overview-strip">

            <div className="monitor-overview-item">
              <Server size={19} />

              <div>
                <span>Backend</span>

                <StatusBadge
                  status={overview.backend.status}
                />
              </div>
            </div>

            <div className="monitor-overview-item">
              <Database size={19} />

              <div>
                <span>Database</span>

                <StatusBadge
                  status={overview.database.status}
                />
              </div>
            </div>

            <div className="monitor-overview-item">
              <Cpu size={19} />

              <div>
                <span>AI Device</span>

                <strong>
                  {overview.models.device}
                </strong>
              </div>
            </div>

            <div className="monitor-overview-item">
              <Clock3 size={19} />

              <div>
                <span>Last updated</span>

                <strong>
                  {formatDate(overview.generated_at)}
                </strong>
              </div>
            </div>

          </section>


          {/* APPLICATION METRICS */}
          <section className="monitor-section">
            <div className="monitor-section-heading">
              <div>
                <h2>Application Metrics</h2>

                <p>
                  Ringkasan aktivitas request dan inference.
                </p>
              </div>
            </div>

            <div className="monitor-metrics-grid">

              <MetricCard
                icon={Activity}
                label="Total Requests"
                value={formatNumber(
                  overview.requests.total_requests,
                  0,
                )}
                description="Total request tercatat"
              />

              <MetricCard
                icon={CheckCircle2}
                label="Successful Requests"
                value={formatNumber(
                  overview.requests.successful_requests,
                  0,
                )}
                description="HTTP 4xx dan 5xx"
              />

              <MetricCard
                icon={AlertTriangle}
                label="Failed Requests"
                value={formatNumber(
                  overview.requests.failed_requests,
                  0,
                )}
                description="Request HTTP 5xx"
              />

              <MetricCard
                icon={Zap}
                label="Inference Requests"
                value={formatNumber(
                  overview.requests.inference_requests,
                  0,
                )}
                description="Request inference terdeteksi"
              />

              <MetricCard
                icon={Clock3}
                label="Average Duration"
                value={`${formatNumber(
                  overview.requests.average_duration_ms,
                )} ms`}
                description="Rata-rata durasi HTTP"
              />

              <MetricCard
                icon={ShieldAlert}
                label="Recorded Errors"
                value={formatNumber(
                  overview.requests.error_count,
                  0,
                )}
                description="Error dalam buffer terakhir"
              />

            </div>
          </section>

          {/* INFERENCE QUEUE */}
          <section className="monitor-section">
            <div className="monitor-section-heading">
              <div>
                <h2>Inference Queue</h2>
                <p>Status pekerjaan yang tersimpan di database. Ini bukan heartbeat worker.</p>
              </div>
              <span className="monitor-device-label">Queue: {overview.inference_queue.status}</span>
            </div>
            <div className="monitor-metrics-grid">
              <MetricCard icon={Clock3} label="Queued" value={formatNumber(overview.inference_queue.queued, 0)} description={overview.inference_queue.oldest_queued_seconds === null ? "Tidak ada job menunggu" : `Job tertua menunggu ${formatNumber(overview.inference_queue.oldest_queued_seconds, 0)} detik`} />
              <MetricCard icon={Activity} label="Running" value={formatNumber(overview.inference_queue.running, 0)} description="Job berstatus berjalan" />
              <MetricCard icon={CheckCircle2} label="Completed" value={formatNumber(overview.inference_queue.completed, 0)} description="Job selesai" />
              <MetricCard icon={AlertTriangle} label="Failed" value={formatNumber(overview.inference_queue.failed, 0)} description="Job gagal" />
            </div>
            <p className="mt-3 text-xs leading-5 text-slate-500">Jika jumlah queued terus meningkat, periksa terminal worker. Status worker idle tidak dapat dipastikan dari API saat ini; panel ini hanya menghitung status job yang tersimpan. {overview.inference_queue.error || ""}</p>
          </section>

          {/* SYSTEM RESOURCES */}
          <section className="monitor-section">
            <div className="monitor-section-heading">
              <div>
                <h2>System Resources</h2>

                <p>
                  Penggunaan resource pada server backend.
                </p>
              </div>

              <StatusBadge
                status={overview.system.status}
              />
            </div>

            <div className="monitor-panel monitor-resource-panel">

              <UsageBar
                label="CPU Usage"
                value={overview.system.cpu_percent}
                description="Penggunaan CPU sistem"
              />

              <UsageBar
                label="RAM Usage"
                value={overview.system.memory_percent}
                description={`${formatNumber(
                  overview.system.memory_used_mb,
                  0,
                )} MB dari ${formatNumber(
                  overview.system.memory_total_mb,
                  0,
                )} MB`}
              />

              <div className="monitor-resource-extra">

                <div>
                  <HardDrive size={18} />

                  <span>Backend Process Memory</span>

                  <strong>
                    {formatNumber(
                      overview.system.process_memory_mb,
                    )} MB
                  </strong>
                </div>

                <div>
                  <Cpu size={18} />

                  <span>Backend Process CPU</span>

                  <strong>
                    {overview.system.process_cpu_percent === null
                      ? "N/A"
                      : `${formatNumber(
                          overview.system.process_cpu_percent,
                        )}%`}
                  </strong>
                </div>

              </div>
            </div>
          </section>


          {/* DATABASE MONITORING */}
          <section className="monitor-section">
            <div className="monitor-section-heading">
              <div>
                <h2>Database Monitoring</h2>

                <p>
                  Pemeriksaan konektivitas database.
                </p>
              </div>

              <StatusBadge
                status={overview.database.status}
              />
            </div>

            <div className="monitor-panel monitor-database-panel">

              <div className="monitor-database-icon">
                <Database size={25} />
              </div>

              <div className="monitor-database-content">
                <strong>Neon PostgreSQL</strong>

                <span>
                  {overview.database.status === "online"
                    ? "Database berhasil merespons SELECT 1."
                    : overview.database.error ||
                      "Database tidak dapat dihubungi."}
                </span>
              </div>

              <div className="monitor-database-latency">
                <span>Query latency</span>

                <strong>
                  {overview.database.latency_ms === null
                    ? "N/A"
                    : `${formatNumber(
                        overview.database.latency_ms,
                      )} ms`}
                </strong>
              </div>

            </div>
          </section>


          {/* AI MODEL MONITORING */}
          <section className="monitor-section">
            <div className="monitor-section-heading">
              <div>
                <h2>AI Model Monitoring</h2>

                <p>
                  Status pemuatan model segmentasi.
                </p>
              </div>

              <span className="monitor-device-label">
                Device: {overview.models.device}
              </span>
            </div>

            <div className="monitor-model-grid">

              <ModelStatusCard
                name="Attention U-Net"
                model={overview.models.attention_unet}
                description="Semantic segmentation · 4 classes"
              />

              <ModelStatusCard
                name="YOLO11-Seg"
                model={overview.models.yolo11_seg}
                description="Instance segmentation · 3 classes"
              />

            </div>
          </section>


          {/* ERROR HISTORY */}
          <section className="monitor-section">
            <div className="monitor-section-heading">
              <div>
                <h2>Application Error History</h2>

                <p>
                  Maksimal 20 error terbaru dari buffer monitoring.
                </p>
              </div>

              <span className="monitor-error-total">
                {errors.length} records
              </span>
            </div>

            <div className="monitor-panel monitor-error-panel">
              <ErrorTable errors={errors} />
            </div>
          </section>


          {/* FOOTER */}
          <footer className="monitor-footer">
            <span>
              BrainTumor-Segmentation · System Monitoring
            </span>

            <span>
              Auto-refresh setiap 30 detik
            </span>
          </footer>

        </>
      )}

    </main>
  );
}
