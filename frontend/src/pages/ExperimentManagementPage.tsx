
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  Activity,
  GitCompareArrows,
  Plus,
  RefreshCw,
  FlaskConical,
  AlertCircle,
} from "lucide-react";

import type { FormEvent } from "react";

import { useAuth } from "../context/AuthContext";

import {
  compareExperiments,
  createExperiment,
  getExperiments,
  addExperimentRun,
} from "../services/experimentApi";
import { getPatients, getPatientMRI, getSegmentationHistory, getImageEvaluations } from "../services/segmentationApi";
import type { PatientSummary, MRIImage } from "../types/segmentation";
import type { SegmentationRecord } from "../types/segmentationStorage";
import type { EvaluationRecord } from "../types/segmentationApi";

import { getModelRegistry } from "../services/modelRegistryApi";
import type { ModelRegistryEntry } from "../services/modelRegistryApi";
import { datasetApi } from "../services/datasetApi";
import type { DatasetListItem, DatasetVersion } from "../types/dataset";

import type {
  Experiment,
  ExperimentCreatePayload,
  ExperimentModel,
} from "../types/experiment";


const MODEL_LABELS: Record<ExperimentModel, string> = {
  attention_unet: "Attention U-Net",
  yolo11_seg: "YOLO11-Seg",
  manual: "Manual",
  combined: "Combined",
};


export default function ExperimentManagementPage() {
  const { user } = useAuth();

  const canCreate =
    user?.role === "admin" ||
    (user?.role === "researcher" || user?.role === "examiner");

  const [items, setItems] = useState<Experiment[]>([]);
  const [selected, setSelected] = useState<string[]>([]);

  const [comparison, setComparison] = useState<
    Array<{
      experiment: Experiment;
      runs: Experiment["runs"];
    }> | null
  >(null);

  const [showForm, setShowForm] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [name, setName] = useState("");
  const [objective, setObjective] = useState("");
  const [description, setDescription] = useState("");
  const [model, setModel] =
    useState<ExperimentModel>("attention_unet");

  const [modelVersion, setModelVersion] = useState("");
  const [seed, setSeed] = useState("42");
  const [preprocessing, setPreprocessing] = useState("{}");
  const [inference, setInference] = useState("{}");
  const [registryEntries, setRegistryEntries] = useState<ModelRegistryEntry[]>([]);
  const [datasets, setDatasets] = useState<DatasetListItem[]>([]);
  const [datasetVersions, setDatasetVersions] = useState<DatasetVersion[]>([]);
  const [selectedRegistryId, setSelectedRegistryId] = useState("");
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [selectedDatasetVersionId, setSelectedDatasetVersionId] = useState("");
  const [runFormExperimentId, setRunFormExperimentId] = useState("");
  const [runArtifacts, setRunArtifacts] = useState<Array<{ record: SegmentationRecord; imageId: string; label: string }>>([]);
  const [runEvaluations, setRunEvaluations] = useState<Array<{ record: EvaluationRecord; imageId: string; label: string }>>([]);
  const [runResultId, setRunResultId] = useState("");
  const [runEvaluationId, setRunEvaluationId] = useState("");
  const [runNotes, setRunNotes] = useState("");
  const [loadingRunArtifacts, setLoadingRunArtifacts] = useState(false);
  const [savingRun, setSavingRun] = useState(false);


  const load = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      setItems(await getExperiments());
    } catch (e) {
      const err = e as {
        response?: {
          data?: {
            detail?: string;
          };
        };
        message?: string;
      };

      setError(
        err.response?.data?.detail ||
        err.message ||
        "Failed to load experiments",
      );
    } finally {
      setLoading(false);
    }
  }, []);


  useEffect(() => {
    void load();
    void Promise.allSettled([getModelRegistry(), datasetApi.list()])
      .then(([registryResult, datasetResult]) => {
        if (registryResult.status === "fulfilled") setRegistryEntries(registryResult.value.filter((item) => item.is_active));
        if (datasetResult.status === "fulfilled") setDatasets(datasetResult.value);
        // Experiment creation remains available without optional registry/dataset links.
      });
  }, [load]);

  useEffect(() => {
    let active = true;
    if (!selectedDatasetId) {
      setDatasetVersions([]);
      setSelectedDatasetVersionId("");
      return;
    }
    void datasetApi.detail(selectedDatasetId).then((dataset) => {
      if (!active) return;
      setDatasetVersions(dataset.versions ?? []);
      setSelectedDatasetVersionId(dataset.versions?.at(-1)?.id ?? "");
    }).catch(() => {
      if (active) {
        setDatasetVersions([]);
        setSelectedDatasetVersionId("");
      }
    });
    return () => { active = false; };
  }, [selectedDatasetId]);


  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setSaving(true);
    setError("");

    try {
      const preprocessingConfig = JSON.parse(preprocessing);
      const inferenceConfig = JSON.parse(inference);

      if (
        typeof preprocessingConfig !== "object" ||
        preprocessingConfig === null ||
        Array.isArray(preprocessingConfig)
      ) {
        throw new Error(
          "Preprocessing configuration must be a JSON object.",
        );
      }

      if (
        typeof inferenceConfig !== "object" ||
        inferenceConfig === null ||
        Array.isArray(inferenceConfig)
      ) {
        throw new Error(
          "Inference configuration must be a JSON object.",
        );
      }

      const payload: ExperimentCreatePayload = {
        name: name.trim(),
        objective: objective.trim() || undefined,
        description: description.trim() || undefined,
        model_name: model,
        model_version: modelVersion.trim() || undefined,
        model_registry_id: selectedRegistryId || undefined,
        dataset_version_id: selectedDatasetVersionId || undefined,
        random_seed: seed.trim()
          ? Number(seed)
          : undefined,
        preprocessing_config: preprocessingConfig,
        inference_config: inferenceConfig,
        model_config: {
          architecture: model,
          model_version: modelVersion.trim() || null,
        },
      };

      await createExperiment(payload);

      setName("");
      setObjective("");
      setDescription("");
      setModelVersion("");
      setSelectedRegistryId("");
      setSelectedDatasetId("");
      setSelectedDatasetVersionId("");
      setSeed("42");
      setPreprocessing("{}");
      setInference("{}");

      setShowForm(false);

      await load();
    } catch (e) {
      const err = e as {
        response?: {
          data?: {
            detail?: string;
          };
        };
        message?: string;
      };

      setError(
        err.response?.data?.detail ||
        err.message ||
        "Could not create experiment.",
      );
    } finally {
      setSaving(false);
    }
  }


  async function openRunForm(experiment: Experiment) {
    setRunFormExperimentId(experiment.id);
    setRunResultId("");
    setRunEvaluationId("");
    setRunNotes("");
    setError("");
    setLoadingRunArtifacts(true);
    try {
      const patients = await getPatients();
      const patientResults = await Promise.all(patients.map(async (patient: PatientSummary) => {
        const images = await getPatientMRI(patient.id);
        return Promise.all(images.map(async (image: MRIImage) => {
          const [results, evaluations] = await Promise.all([
            getSegmentationHistory(image.id),
            getImageEvaluations(image.id),
          ]);
          const patientLabel = patient.subject_label || patient.full_name || patient.name || patient.id.slice(0, 8);
          const imageLabel = image.original_filename || image.filename || image.file_name || image.id.slice(0, 8);
          return {
            artifacts: results.map((record) => ({ record, imageId: image.id, label: `${patientLabel} · ${imageLabel} · ${record.model_name} · v${record.version} (${record.result_type})` })),
            evaluations: evaluations.map((record) => ({ record, imageId: image.id, label: `${patientLabel} · ${imageLabel} · ${new Date(record.created_at).toLocaleString()}` })),
          };
        }));
      }));
      const flattened = patientResults.flat(2);
      setRunArtifacts(flattened.flatMap((item) => item.artifacts));
      setRunEvaluations(flattened.flatMap((item) => item.evaluations));
    } catch (err) {
      const value = err as { response?: { data?: { detail?: string } }; message?: string };
      setError(value.response?.data?.detail || value.message || "Gagal memuat hasil segmentasi dan evaluasi untuk run.");
      setRunFormExperimentId("");
    } finally {
      setLoadingRunArtifacts(false);
    }
  }

  async function submitExperimentRun(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const experiment = items.find((item) => item.id === runFormExperimentId);
    const artifact = runArtifacts.find((item) => item.record.id === runResultId);
    if (!experiment || !artifact) {
      setError("Pilih hasil segmentasi yang valid.");
      return;
    }
    setSavingRun(true);
    setError("");
    try {
      await addExperimentRun(experiment.id, {
        segmentation_result_id: artifact.record.id,
        evaluation_result_id: runEvaluationId || undefined,
        notes: runNotes.trim() || undefined,
      });
      setRunFormExperimentId("");
      await load();
    } catch (err) {
      const value = err as { response?: { data?: { detail?: string } }; message?: string };
      setError(value.response?.data?.detail || value.message || "Gagal menyimpan experiment run.");
    } finally {
      setSavingRun(false);
    }
  }

  async function runComparison() {
    setError("");

    try {
      setComparison(
        await compareExperiments(selected),
      );
    } catch (e) {
      const err = e as {
        response?: {
          data?: {
            detail?: string;
          };
        };
        message?: string;
      };

      setError(
        err.response?.data?.detail ||
        err.message ||
        "Comparison failed",
      );
    }
  }


  function toggleSelected(id: string) {
    setSelected((current) =>
      current.includes(id)
        ? current.filter((value) => value !== id)
        : current.length < 10
          ? [...current, id]
          : current,
    );

    setComparison(null);
  }


  return (
    <div
      className="page-content"
      style={{
        display: "grid",
        gap: 20,
      }}
    >
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            RESEARCH / REPRODUCIBILITY
          </div>

          <h1>Experiment Tracking</h1>

          <p>
            Record model, preprocessing, inference
            configuration, dataset version, and
            evaluation snapshots.
          </p>
        </div>

        <div className="heading-action">
          <button
            className="secondary-button"
            onClick={() => void load()}
            disabled={loading}
          >
            <RefreshCw size={16} />
            Refresh
          </button>

          {canCreate && (
            <button
              className="primary-button"
              onClick={() =>
                setShowForm((value) => !value)
              }
            >
              <Plus size={16} />
              New experiment
            </button>
          )}
        </div>
      </div>


      {error && (
        <div className="notice-banner">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}


      {showForm && canCreate && (
        <section className="panel section-card">
          <div className="panel-heading">
            <div>
              <h2>Create experiment</h2>
              <p>
                Configuration is stored as a
                reproducibility snapshot.
              </p>
            </div>

            <FlaskConical size={20} />
          </div>

          <form
            onSubmit={submit}
            style={{
              display: "grid",
              gap: 14,
            }}
          >
            <label className="form-field">
              <span>Experiment name *</span>

              <input
                required
                minLength={2}
                maxLength={160}
                value={name}
                onChange={(event) =>
                  setName(event.target.value)
                }
                placeholder="e.g. Attention U-Net baseline"
              />
            </label>

            <label className="form-field">
              <span>Objective</span>

              <textarea
                value={objective}
                onChange={(event) =>
                  setObjective(event.target.value)
                }
                rows={2}
              />
            </label>

            <label className="form-field">
              <span>Description</span>

              <textarea
                value={description}
                onChange={(event) =>
                  setDescription(event.target.value)
                }
                rows={2}
              />
            </label>

            <div className="form-grid">
              <label className="form-field">
                <span>Model</span>

                <select
                  value={model}
                  onChange={(event) => {
                    const nextModel = event.target.value as ExperimentModel;
                    setModel(nextModel);
                    setSelectedRegistryId("");
                  }}
                >
                  {Object.entries(MODEL_LABELS).map(
                    ([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ),
                  )}
                </select>
              </label>

              <label className="form-field">
                <span>Model version / checkpoint</span>

                <input
                  value={modelVersion}
                  onChange={(event) =>
                    setModelVersion(event.target.value)
                  }
                  placeholder="e.g. v1 / best.pt"
                />
              </label>

              <label className="form-field">
                <span>Random seed</span>

                <input
                  type="number"
                  min="0"
                  max="2147483647"
                  value={seed}
                  onChange={(event) =>
                    setSeed(event.target.value)
                  }
                />
              </label>
            </div>

            <div className="form-grid">
              <label className="form-field">
                <span>Registered model (optional)</span>
                <select value={selectedRegistryId} onChange={(event) => setSelectedRegistryId(event.target.value)}>
                  <option value="">Use configured model without registry link</option>
                  {registryEntries.filter((entry) => (model === "attention_unet" && entry.model_name === "Attention U-Net") || (model === "yolo11_seg" && entry.model_name === "YOLO11-Seg")).map((entry) => <option key={entry.id} value={entry.id}>{entry.model_name} · {entry.model_format}</option>)}
                </select>
              </label>
              <label className="form-field">
                <span>Dataset (optional)</span>
                <select value={selectedDatasetId} onChange={(event) => setSelectedDatasetId(event.target.value)}>
                  <option value="">No dataset link</option>
                  {datasets.map((dataset) => <option key={dataset.id} value={dataset.id}>{dataset.name} · {dataset.image_count} MRI</option>)}
                </select>
              </label>
              <label className="form-field">
                <span>Dataset snapshot version</span>
                <select value={selectedDatasetVersionId} onChange={(event) => setSelectedDatasetVersionId(event.target.value)} disabled={!datasetVersions.length}>
                  <option value="">No snapshot selected</option>
                  {datasetVersions.map((version) => <option key={version.id} value={version.id}>v{version.version_number} · {version.images.length} images</option>)}
                </select>
              </label>
            </div>

            <label className="form-field">
              <span>
                Preprocessing configuration (JSON)
              </span>

              <textarea
                value={preprocessing}
                onChange={(event) =>
                  setPreprocessing(event.target.value)
                }
                rows={4}
                spellCheck={false}
              />
            </label>

            <label className="form-field">
              <span>
                Inference configuration (JSON)
              </span>

              <textarea
                value={inference}
                onChange={(event) =>
                  setInference(event.target.value)
                }
                rows={4}
                spellCheck={false}
              />
            </label>

            <div className="button-row">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setShowForm(false)}
              >
                Cancel
              </button>

              <button
                className="primary-button"
                disabled={saving}
              >
                {saving
                  ? "Saving..."
                  : "Create experiment"}
              </button>
            </div>
          </form>
        </section>
      )}


      <section className="panel section-card">
        <div className="panel-heading">
          <div>
            <h2>Experiments</h2>
            <p>
              {items.length} recorded experiments
            </p>
          </div>

          <Activity size={20} />
        </div>

        {loading ? (
          <p>Loading experiments...</p>
        ) : items.length === 0 ? (
          <div className="empty-state">
            <FlaskConical size={28} />
            <h3>No experiments yet</h3>
            <p>
              Create an experiment to start tracking
              reproducible model runs.
            </p>
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Select</th>
                  <th>Name</th>
                  <th>Model</th>
                  <th>Status</th>
                  <th>Runs</th>
                  <th>Seed</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <input
                        aria-label={`Select ${item.name}`}
                        type="checkbox"
                        checked={selected.includes(item.id)}
                        onChange={() =>
                          toggleSelected(item.id)
                        }
                      />
                    </td>

                    <td>
                      <strong>{item.name}</strong>
                      <div className="muted-text">
                        {item.objective ||
                          item.description ||
                          "No objective supplied"}
                      </div>
                    </td>

                    <td>
                      {MODEL_LABELS[item.model_name]}
                    </td>

                    <td>
                      <span className="status-pill">
                        {item.status}
                      </span>
                    </td>

                    <td>{item.runs?.length ?? 0}</td>

                    <td>{item.random_seed ?? "—"}</td>

                    <td>
                      {new Date(
                        item.created_at,
                      ).toLocaleDateString()}
                    </td>
                    <td>
                      {canCreate && <button type="button" className="secondary-button" onClick={() => void openRunForm(item)} disabled={loadingRunArtifacts}>Attach run</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div
          className="button-row"
          style={{ marginTop: 16 }}
        >
          <span>
            {selected.length} selected (2–10 required)
          </span>

          <button
            className="secondary-button"
            disabled={
              selected.length < 2 ||
              selected.length > 10
            }
            onClick={() => void runComparison()}
          >
            <GitCompareArrows size={16} />
            Compare selected
          </button>
        </div>
      </section>


      {runFormExperimentId && (
        <section className="panel section-card">
          <div className="panel-heading">
            <div><h2>Attach completed run</h2><p>Hubungkan hasil segmentasi tersimpan dengan experiment. Inference tidak dijalankan dari formulir ini.</p></div>
            <FlaskConical size={20}/>
          </div>
          {loadingRunArtifacts ? <p className="muted-text">Memuat hasil segmentasi dan evaluasi yang dapat diakses…</p> : (
            <form onSubmit={submitExperimentRun} style={{ display: "grid", gap: 14 }}>
              <label className="form-field"><span>Saved segmentation result *</span>
                <select required value={runResultId} onChange={(event) => { setRunResultId(event.target.value); setRunEvaluationId(""); }}>
                  <option value="">Select saved result</option>
                  {runArtifacts.filter(({ record }) => {
                    const target = items.find((item) => item.id === runFormExperimentId)?.model_name;
                    return target === "combined" || record.model_name === target || (target === "manual" && record.model_name === "manual");
                  }).map(({ record, label }) => <option key={record.id} value={record.id}>{label}</option>)}
                </select>
              </label>
              <label className="form-field"><span>Evaluation snapshot (optional)</span>
                <select value={runEvaluationId} onChange={(event) => setRunEvaluationId(event.target.value)} disabled={!runResultId}>
                  <option value="">No evaluation linked</option>
                  {runEvaluations.filter((item) => item.imageId === runArtifacts.find((artifact) => artifact.record.id === runResultId)?.imageId).map(({ record, label }) => <option key={record.id} value={record.id}>{label}</option>)}
                </select>
              </label>
              <label className="form-field"><span>Run notes</span><textarea value={runNotes} onChange={(event) => setRunNotes(event.target.value)} rows={3} maxLength={5000}/></label>
              <div className="button-row"><button type="button" className="secondary-button" onClick={() => setRunFormExperimentId("")}>Cancel</button><button type="submit" className="primary-button" disabled={savingRun || !runResultId}>{savingRun ? "Saving run…" : "Attach run to experiment"}</button></div>
            </form>
          )}
        </section>
      )}

      {comparison && (
        <section className="panel section-card">
          <div className="panel-heading">
            <div>
              <h2>Experiment comparison</h2>
              <p>
                Configuration and recorded run snapshots.
              </p>
            </div>

            <GitCompareArrows size={20} />
          </div>

          <div style={{ overflowX: "auto" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Property</th>

                  {comparison.map(({ experiment }) => (
                    <th key={experiment.id}>
                      {experiment.name}
                    </th>
                  ))}
                </tr>
              </thead>

              <tbody>
                <tr>
                  <td>Model</td>
                  {comparison.map(({ experiment }) => (
                    <td key={experiment.id}>
                      {MODEL_LABELS[experiment.model_name]}
                    </td>
                  ))}
                </tr>

                <tr>
                  <td>Model version</td>
                  {comparison.map(({ experiment }) => (
                    <td key={experiment.id}>
                      {experiment.model_version || "—"}
                    </td>
                  ))}
                </tr>

                <tr>
                  <td>Dataset version ID</td>
                  {comparison.map(({ experiment }) => (
                    <td key={experiment.id}>
                      {experiment.dataset_version_id || "—"}
                    </td>
                  ))}
                </tr>

                <tr>
                  <td>Random seed</td>
                  {comparison.map(({ experiment }) => (
                    <td key={experiment.id}>
                      {experiment.random_seed ?? "—"}
                    </td>
                  ))}
                </tr>

                <tr>
                  <td>Preprocessing</td>
                  {comparison.map(({ experiment }) => (
                    <td key={experiment.id}>
                      <pre
                        style={{
                          whiteSpace: "pre-wrap",
                          maxWidth: 280,
                        }}
                      >
                        {JSON.stringify(
                          experiment.preprocessing_config,
                          null,
                          2,
                        )}
                      </pre>
                    </td>
                  ))}
                </tr>

                <tr>
                  <td>Inference config</td>
                  {comparison.map(({ experiment }) => (
                    <td key={experiment.id}>
                      <pre
                        style={{
                          whiteSpace: "pre-wrap",
                          maxWidth: 280,
                        }}
                      >
                        {JSON.stringify(
                          experiment.inference_config,
                          null,
                          2,
                        )}
                      </pre>
                    </td>
                  ))}
                </tr>

                <tr>
                  <td>Recorded runs</td>
                  {comparison.map(({ experiment, runs }) => (
                    <td key={experiment.id}>
                      {runs.length}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>

          {comparison.map(({ experiment, runs }) => (
            <div
              key={experiment.id}
              style={{ marginTop: 18 }}
            >
              <h3>
                {experiment.name} — Run history
              </h3>

              {runs.length === 0 ? (
                <p>No runs attached yet.</p>
              ) : (
                runs.map((run) => (
                  <div
                    key={run.id}
                    className="system-row"
                    style={{ padding: 10 }}
                  >
                    <strong>
                      {new Date(
                        run.created_at,
                      ).toLocaleString()}
                    </strong>

                    <span>
                      Inference:{" "}
                      {run.inference_time_ms ?? "—"} ms
                    </span>

                    <pre
                      style={{ whiteSpace: "pre-wrap" }}
                    >
                      {JSON.stringify(
                        run.metrics_snapshot,
                        null,
                        2,
                      )}
                    </pre>
                  </div>
                ))
              )}
            </div>
          ))}
        </section>
      )}


      <p className="muted-text">
        Runs are linked to existing segmentation and
        evaluation records. This module does not launch
        model training or inference; it records completed
        outputs for reproducibility.
      </p>
    </div>
  );
}
