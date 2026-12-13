
import type {
  AnalyticsSummary,
  ModelAnalyticsSummary,
} from "../types/analytics";

type ModelKey = "attention_unet" | "yolo11_seg";

const MODEL_LABELS: Record<ModelKey, string> = {
  attention_unet: "Attention U-Net",
  yolo11_seg: "YOLO11-Seg",
};

function formatPercent(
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

  return `${value.toFixed(3)} ${unit}`;
}

function formatTime(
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

function ModelBenchmarkCard({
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
            {summary.image_count} MRI unik ·{" "}
            {summary.evaluation_count} evaluasi
          </p>
        </div>
      </div>

      <div className="metric-mini-grid">
        <div>
          <span>Average Dice</span>
          <strong>{formatPercent(summary.avg_dice)}</strong>
        </div>

        <div>
          <span>Average IoU</span>
          <strong>{formatPercent(summary.avg_iou)}</strong>
        </div>

        <div>
          <span>Hausdorff Distance</span>
          <strong>
            {formatDistance(
              summary.avg_hausdorff_distance,
              summary.distance_unit,
            )}
          </strong>
        </div>

        <div>
          <span>HD95</span>
          <strong>
            {formatDistance(
              summary.avg_hd95,
              summary.distance_unit,
            )}
          </strong>
        </div>
      </div>

      <div className="property-list">
        <div>
          <span>Average inference time</span>
          <strong>
            {formatTime(summary.avg_inference_time_ms)}
          </strong>
        </div>

        <div>
          <span>Minimum inference time</span>
          <strong>
            {formatTime(summary.min_inference_time_ms)}
          </strong>
        </div>

        <div>
          <span>Maximum inference time</span>
          <strong>
            {formatTime(summary.max_inference_time_ms)}
          </strong>
        </div>

        <div>
          <span>Inference time samples</span>
          <strong>
            {summary.inference_time_sample_count}
          </strong>
        </div>
      </div>
    </section>
  );
}

export default function EvaluationBenchmarkPanel({
  data,
}: {
  data: AnalyticsSummary;
}) {
  const models: ModelKey[] = [
    "attention_unet",
    "yolo11_seg",
  ];

  const attention = data.models.attention_unet;
  const yolo = data.models.yolo11_seg;

  return (
    <section className="section-card">
      <div className="panel-heading">
        <div>
          <h2>Evaluation & Benchmarking</h2>
          <p>
            Aggregated results from saved evaluations across
            accessible MRI images.
          </p>
        </div>
      </div>

      <div className="stats-grid">
        <div className="stat-card">
          <span className="stat-label">
            Unique MRI evaluated
          </span>
          <strong className="stat-value">
            {data.total_images_evaluated}
          </strong>
        </div>

        <div className="stat-card">
          <span className="stat-label">
            Evaluation records
          </span>
          <strong className="stat-value">
            {data.total_evaluations}
          </strong>
        </div>

        <div className="stat-card">
          <span className="stat-label">
            Model evaluations
          </span>
          <strong className="stat-value">
            {data.total_model_evaluations}
          </strong>
        </div>
      </div>

      <div className="two-column-layout">
        {models.map((model) => (
          <ModelBenchmarkCard
            key={model}
            model={model}
            summary={data.models[model]}
          />
        ))}
      </div>

      <section className="panel section-card">
        <div className="panel-heading">
          <div>
            <h2>Boundary distance comparison</h2>
            <p>
              Lower Hausdorff Distance and HD95 indicate
              smaller boundary differences.
            </p>
          </div>
        </div>

        <div style={{ overflowX: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>Attention U-Net</th>
                <th>YOLO11-Seg</th>
              </tr>
            </thead>

            <tbody>
              <tr>
                <td>Hausdorff Distance</td>
                <td>
                  {formatDistance(
                    attention.avg_hausdorff_distance,
                    attention.distance_unit,
                  )}
                </td>
                <td>
                  {formatDistance(
                    yolo.avg_hausdorff_distance,
                    yolo.distance_unit,
                  )}
                </td>
              </tr>

              <tr>
                <td>HD95</td>
                <td>
                  {formatDistance(
                    attention.avg_hd95,
                    attention.distance_unit,
                  )}
                </td>
                <td>
                  {formatDistance(
                    yolo.avg_hd95,
                    yolo.distance_unit,
                  )}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {models.map((model) => {
        const summary = data.models[model];

        return (
          <section
            className="panel section-card"
            key={`${model}-classes`}
          >
            <div className="panel-heading">
              <div>
                <h2>
                  {MODEL_LABELS[model]} — Class-level benchmark
                </h2>
                <p>
                  Average boundary distance for each tumor class.
                </p>
              </div>
            </div>

            {summary.classes.length === 0 ? (
              <p>No class-level metrics available.</p>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Tumor class</th>
                      <th>Evaluations</th>
                      <th>Dice</th>
                      <th>IoU</th>
                      <th>Hausdorff</th>
                      <th>HD95</th>
                    </tr>
                  </thead>

                  <tbody>
                    {summary.classes.map((item) => (
                      <tr key={item.class_id}>
                        <td>{item.class_name}</td>
                        <td>{item.evaluation_count}</td>
                        <td>{formatPercent(item.avg_dice)}</td>
                        <td>{formatPercent(item.avg_iou)}</td>
                        <td>
                          {formatDistance(
                            item.avg_hausdorff_distance,
                            summary.distance_unit,
                          )}
                        </td>
                        <td>
                          {formatDistance(
                            item.avg_hd95,
                            summary.distance_unit,
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}

      <p className="text-muted">
        Distance values are reported in pixels. They are not
        physical millimeter measurements because MRI pixel-spacing
        metadata is not currently supplied to the evaluation engine.
      </p>
    </section>
  );
}
