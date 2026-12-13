
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
  Activity,
  Brain,
  Clock3,
  RefreshCw,
  BarChart3,
  CalendarDays,
  AlertCircle,
  Ruler,
  Image,
} from "lucide-react";

import { getAnalyticsSummary } from "../services/analyticsApi";

import type {
  AnalyticsSummary,
  ModelAnalyticsSummary,
  ClassAnalyticsSummary,
} from "../types/analytics";

type ModelKey = "attention_unet" | "yolo11_seg";

const MODEL_LABELS: Record<ModelKey, string> = {
  attention_unet: "Attention U-Net",
  yolo11_seg: "YOLO11-Seg",
};

const METRICS = [
  {
    key: "avg_dice",
    label: "Dice Score",
    type: "percentage",
  },
  {
    key: "avg_iou",
    label: "IoU",
    type: "percentage",
  },
  {
    key: "avg_precision",
    label: "Precision",
    type: "percentage",
  },
  {
    key: "avg_recall",
    label: "Recall",
    type: "percentage",
  },
  {
    key: "avg_hausdorff_distance",
    label: "Hausdorff Distance",
    type: "distance",
  },
  {
    key: "avg_hd95",
    label: "HD95",
    type: "distance",
  },
] as const;

function formatMetric(
  value: number | null | undefined,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "—";
  }

  return `${(value * 100).toFixed(2)}%`;
}

function formatDistance(
  value: number | null | undefined,
  unit: string,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "—";
  }

  return `${value.toFixed(2)} ${unit}`;
}

function formatDuration(
  value: number | null | undefined,
): string {
  if (
    value === null ||
    value === undefined ||
    !Number.isFinite(value)
  ) {
    return "—";
  }

  return `${value.toFixed(2)} ms`;
}

function formatMetricValue(
  value: number | null | undefined,
  type: "percentage" | "distance",
  distanceUnit = "px",
): string {
  if (type === "distance") {
    return formatDistance(value, distanceUnit);
  }

  return formatMetric(value);
}

function MetricCard({
  label,
  value,
  note,
  icon: Icon,
}: {
  label: string;
  value: string;
  note: string;
  icon: typeof Activity;
}) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <div className="stat-icon">
          <Icon size={19} />
        </div>

        <span className="stat-label">{label}</span>
      </div>

      <strong className="stat-value">{value}</strong>

      <span className="stat-note">{note}</span>
    </div>
  );
}

function MetricComparison({
  attention,
  yolo,
}: {
  attention: ModelAnalyticsSummary;
  yolo: ModelAnalyticsSummary;
}) {
  return (
    <section className="panel section-card">
      <div className="panel-heading">
        <div>
          <h2>Model performance comparison</h2>

          <p>
            Average evaluation metrics from saved evaluation records.
          </p>
        </div>
      </div>

      <div
        className="table-toolbar"
        style={{
          display: "grid",
          gridTemplateColumns: "1.5fr 1fr 1fr",
          gap: 12,
        }}
      >
        <strong>Evaluation metric</strong>
        <strong>Attention U-Net</strong>
        <strong>YOLO11-Seg</strong>
      </div>

      {METRICS.map((metric) => (
        <div
          key={metric.key}
          className="system-row"
          style={{
            display: "grid",
            gridTemplateColumns: "1.5fr 1fr 1fr",
            alignItems: "center",
            gap: 12,
            padding: "14px 0",
          }}
        >
          <strong>{metric.label}</strong>

          <span>
            {formatMetricValue(
              attention[metric.key],
              metric.type,
              attention.distance_unit,
            )}
          </span>

          <span>
            {formatMetricValue(
              yolo[metric.key],
              metric.type,
              yolo.distance_unit,
            )}
          </span>
        </div>
      ))}

      <p
        style={{
          marginTop: 14,
          fontSize: 12,
          opacity: 0.7,
        }}
      >
        Dice, IoU, Precision, and Recall are percentages.
        Hausdorff Distance and HD95 use the distance unit
        reported by the backend.
      </p>
    </section>
  );
}

function ModelSummaryCard({
  model,
  summary,
}: {
  model: ModelKey;
  summary: ModelAnalyticsSummary;
}) {
  return (
    <section className="panel section-card">
      <div className="panel-heading">
        <div>
          <h2>{MODEL_LABELS[model]}</h2>

          <p>
            {summary.evaluation_count} model evaluations
          </p>
        </div>

        <div className="stat-icon">
          <Brain size={20} />
        </div>
      </div>

      <div className="metric-mini-grid">
        {METRICS.map((metric) => (
          <div key={metric.key}>
            <span>{metric.label}</span>

            <strong>
              {formatMetricValue(
                summary[metric.key],
                metric.type,
                summary.distance_unit,
              )}
            </strong>
          </div>
        ))}
      </div>

      <div className="property-list">
        <div>
          <span>Average inference time</span>

          <strong>
            {formatDuration(summary.avg_inference_time_ms)}
          </strong>
        </div>

        <div>
          <span>Minimum inference time</span>

          <strong>
            {formatDuration(summary.min_inference_time_ms)}
          </strong>
        </div>

        <div>
          <span>Maximum inference time</span>

          <strong>
            {formatDuration(summary.max_inference_time_ms)}
          </strong>
        </div>

        <div>
          <span>Inference time samples</span>

          <strong>
            {summary.inference_time_sample_count}
          </strong>
        </div>

        <div>
          <span>Images evaluated</span>

          <strong>{summary.image_count}</strong>
        </div>

        <div>
          <span>Valid model evaluations</span>

          <strong>{summary.evaluation_count}</strong>
        </div>
      </div>
    </section>
  );
}

function ClassMetricsTable({
  model,
  classes,
  distanceUnit,
}: {
  model: ModelKey;
  classes: ClassAnalyticsSummary[];
  distanceUnit: string;
}) {
  return (
    <div>
      <h3 style={{ margin: "18px 0 12px" }}>
        {MODEL_LABELS[model]}
      </h3>

      {classes.length === 0 ? (
        <p>No class-level metrics available.</p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Class</th>
                <th>Evaluations</th>
                <th>Dice</th>
                <th>IoU</th>
                <th>Precision</th>
                <th>Recall</th>
                <th>HD ({distanceUnit})</th>
                <th>HD95 ({distanceUnit})</th>
              </tr>
            </thead>

            <tbody>
              {classes.map((item) => (
                <tr key={item.class_id}>
                  <td>{item.class_name}</td>

                  <td>{item.evaluation_count}</td>

                  <td>{formatMetric(item.avg_dice)}</td>

                  <td>{formatMetric(item.avg_iou)}</td>

                  <td>{formatMetric(item.avg_precision)}</td>

                  <td>{formatMetric(item.avg_recall)}</td>

                  <td>
                    {formatDistance(
                      item.avg_hausdorff_distance,
                      distanceUnit,
                    )}
                  </td>

                  <td>
                    {formatDistance(
                      item.avg_hd95,
                      distanceUnit,
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsSummary | null>(null);

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const result = await getAnalyticsSummary({
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      });

      setData(result);
    } catch (err) {
      const errorData = err as {
        response?: {
          data?: {
            detail?: string;
          };
        };
        message?: string;
      };

      setError(
        errorData.response?.data?.detail ||
          errorData.message ||
          "Failed to load aggregate analytics.",
      );
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const attention = data?.models.attention_unet;
  const yolo = data?.models.yolo11_seg;

  const hasEvaluationData =
    (data?.total_model_evaluations ?? 0) > 0;

  const clearFilters = () => {
    setStartDate("");
    setEndDate("");
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            RESEARCH / ANALYTICS
          </div>

          <h1>Aggregate Analytics</h1>

          <p>
            Research performance statistics from saved model
            evaluations.
          </p>
        </div>

        <div className="heading-action">
          <button
            className="secondary-button"
            onClick={() => void loadAnalytics()}
            disabled={loading}
          >
            <RefreshCw
              size={16}
              className={loading ? "animate-spin" : ""}
            />

            Refresh
          </button>
        </div>
      </div>

      <section className="panel section-card">
        <div className="panel-heading">
          <div>
            <h2>Evaluation period</h2>

            <p>
              Filter aggregate metrics by evaluation date.
            </p>
          </div>

          <CalendarDays size={20} />
        </div>

        <div className="form-grid">
          <label className="form-field">
            <span>Start date</span>

            <input
              type="date"
              value={startDate}
              max={endDate || undefined}
              onChange={(event) =>
                setStartDate(event.target.value)
              }
            />
          </label>

          <label className="form-field">
            <span>End date</span>

            <input
              type="date"
              value={endDate}
              min={startDate || undefined}
              onChange={(event) =>
                setEndDate(event.target.value)
              }
            />
          </label>
        </div>

        <div className="button-row">
          <button
            className="secondary-button"
            onClick={clearFilters}
            disabled={
              loading || (!startDate && !endDate)
            }
          >
            Clear filters
          </button>

          <button
            className="primary-button"
            onClick={() => void loadAnalytics()}
            disabled={loading}
          >
            <BarChart3 size={16} />
            Apply filters
          </button>
        </div>
      </section>

      {error && (
        <div className="notice-banner">
          <AlertCircle size={20} />

          <div>
            <strong>
              Analytics could not be loaded
            </strong>

            <p>{error}</p>
          </div>
        </div>
      )}

      {loading && (
        <section className="panel empty-state">
          <RefreshCw
            size={26}
            className="animate-spin"
          />

          <h3>Loading analytics...</h3>

          <p>
            Retrieving saved evaluation records.
          </p>
        </section>
      )}

      {!loading && !error && data && (
        <>
          <div className="stats-grid">
            <MetricCard
              icon={Activity}
              label="Total evaluations"
              value={String(data.total_evaluations)}
              note="Accessible evaluation records"
            />

            <MetricCard
              icon={Brain}
              label="Model evaluations"
              value={String(data.total_model_evaluations)}
              note="Valid model evaluation results"
            />

            <MetricCard
              icon={Image}
              label="Images evaluated"
              value={String(data.total_images_evaluated)}
              note="Unique evaluated MRI images"
            />

            <MetricCard
              icon={Clock3}
              label="Attention U-Net runs"
              value={String(
                attention?.evaluation_count ?? 0,
              )}
              note="Saved evaluations"
            />

            <MetricCard
              icon={Clock3}
              label="YOLO11-Seg runs"
              value={String(
                yolo?.evaluation_count ?? 0,
              )}
              note="Saved evaluations"
            />
          </div>

          {!hasEvaluationData ? (
            <section className="panel empty-state">
              <div className="empty-icon">
                <BarChart3 size={28} />
              </div>

              <h3>No evaluation data available</h3>

              <p>
                Run model inference, save the prediction,
                provide a ground-truth annotation, and
                create an evaluation before viewing
                aggregate metrics. Prediction masks alone
                are not sufficient to calculate evaluation scores.
              </p>
              <Link to="/comparison" className="mt-4 inline-flex items-center gap-2 rounded-lg bg-emerald-800 px-4 py-2.5 text-sm font-semibold text-white">Open Model Comparison & Evaluation</Link>
            </section>
          ) : !attention || !yolo ? (
            <section className="panel empty-state">
              <AlertCircle size={28} />

              <h3>Incomplete analytics data</h3>

              <p>
                Model evaluation records exist, but one
                or both model summaries are unavailable.
                Please refresh or check the analytics API response.
              </p>
            </section>
          ) : (
            <>
              <div className="two-column-layout">
                <ModelSummaryCard
                  model="attention_unet"
                  summary={attention}
                />

                <ModelSummaryCard
                  model="yolo11_seg"
                  summary={yolo}
                />
              </div>

              <MetricComparison
                attention={attention}
                yolo={yolo}
              />

              <section className="panel section-card">
                <div className="panel-heading">
                  <div>
                    <h2>Class-level evaluation</h2>

                    <p>
                      Average metrics for each tumor class.
                    </p>
                  </div>

                  <Ruler size={20} />
                </div>

                <ClassMetricsTable
                  model="attention_unet"
                  classes={attention.classes}
                  distanceUnit={attention.distance_unit}
                />

                <ClassMetricsTable
                  model="yolo11_seg"
                  classes={yolo.classes}
                  distanceUnit={yolo.distance_unit}
                />
              </section>
            </>
          )}
        </>
      )}
    </>
  );
}
