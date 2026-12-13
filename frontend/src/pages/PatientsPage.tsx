
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import type { FormEvent } from "react";

import {
  AlertCircle,
  CheckCircle2,
  Eye,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Users,
  X,
} from "lucide-react";

import { isAxiosError } from "axios";

import { useAuth } from "../context/AuthContext";

import {
  createPatient,
  getPatients,
  updatePatient,
} from "../services/segmentationApi";

import type {
  PatientCreatePayload,
  PatientUpdatePayload,
} from "../services/segmentationApi";

import type {
  PatientSummary,
} from "../types/segmentation";

type PatientForm = {
  subject_label: string;
  age: string;
  notes: string;
};

type Notice = {
  type: "success" | "error";
  message: string;
};

const EMPTY_FORM: PatientForm = {
  subject_label: "",
  age: "",
  notes: "",
};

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
      return "Anda tidak memiliki izin melakukan tindakan ini.";
    }

    if (error.response?.status === 404) {
      return "Data pasien tidak ditemukan.";
    }

    if (error.response?.status === 422) {
      return "Data yang dimasukkan tidak sesuai validasi backend.";
    }
  }

  return error instanceof Error
    ? error.message
    : "Terjadi kesalahan yang tidak diketahui.";
}

function formatDate(value?: string): string {
  if (!value) return "-";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "-";

  return new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function getPatientLabel(patient: PatientSummary): string {
  return (
    patient.subject_label ||
    patient.full_name ||
    patient.name ||
    "Unnamed patient"
  );
}

function validateForm(
  form: PatientForm,
): string | null {
  if (form.subject_label.trim().length < 2) {
    return "Label pasien minimal 2 karakter.";
  }

  if (form.subject_label.trim().length > 150) {
    return "Label pasien maksimal 150 karakter.";
  }

  if (form.age.trim()) {
    const age = Number(form.age);

    if (
      !Number.isInteger(age) ||
      age < 0 ||
      age > 120
    ) {
      return "Usia harus berupa bilangan bulat antara 0–120.";
    }
  }

  if (form.notes.length > 5000) {
    return "Catatan maksimal 5000 karakter.";
  }

  return null;
}

export default function PatientsPage() {
  const { user } = useAuth();

  const canManagePatients =
    user?.role === "admin" ||
    (user?.role === "researcher" || user?.role === "examiner");

  const [patients, setPatients] = useState<PatientSummary[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [query, setQuery] = useState("");

  const [formOpen, setFormOpen] = useState(false);
  const [editingPatient, setEditingPatient] =
    useState<PatientSummary | null>(null);

  const [selectedPatient, setSelectedPatient] =
    useState<PatientSummary | null>(null);

  const [form, setForm] = useState<PatientForm>(EMPTY_FORM);

  const [notice, setNotice] = useState<Notice | null>(null);
  const [formError, setFormError] = useState("");

  /* =====================================================
     LOAD PATIENTS
  ===================================================== */

  const loadPatients = useCallback(async () => {
    setLoading(true);
    setNotice(null);

    try {
      const result = await getPatients();

      setPatients(result);
    } catch (error) {
      setNotice({
        type: "error",
        message: getErrorMessage(error),
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPatients();
  }, [loadPatients]);

  /* =====================================================
     SEARCH
  ===================================================== */

  const filteredPatients = useMemo(() => {
    const normalized = query.trim().toLowerCase();

    if (!normalized) return patients;

    return patients.filter((patient) => {
      const searchable = [
        patient.patient_code,
        patient.subject_label,
        patient.full_name,
        patient.name,
        patient.notes,
        patient.age?.toString(),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();

      return searchable.includes(normalized);
    });
  }, [patients, query]);

  /* =====================================================
     FORM HELPERS
  ===================================================== */

  function openCreateForm() {
    setEditingPatient(null);
    setSelectedPatient(null);
    setForm(EMPTY_FORM);
    setFormError("");
    setNotice(null);
    setFormOpen(true);
  }

  function openEditForm(patient: PatientSummary) {
    setEditingPatient(patient);
    setSelectedPatient(null);

    setForm({
      subject_label: patient.subject_label ?? "",
      age:
        patient.age === null ||
        patient.age === undefined
          ? ""
          : String(patient.age),
      notes: patient.notes ?? "",
    });

    setFormError("");
    setNotice(null);
    setFormOpen(true);
  }

  function closeForm() {
    if (saving) return;

    setFormOpen(false);
    setEditingPatient(null);
    setForm(EMPTY_FORM);
    setFormError("");
  }

  function updateForm<K extends keyof PatientForm>(
    key: K,
    value: PatientForm[K],
  ) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
    }));
  }

  /* =====================================================
     SAVE PATIENT
  ===================================================== */

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (!canManagePatients) {
      setFormError("Akun Anda tidak memiliki izin.");
      return;
    }

    const validationError = validateForm(form);

    if (validationError) {
      setFormError(validationError);
      return;
    }

    const age =
      form.age.trim() === ""
        ? null
        : Number(form.age);

    const payload: PatientCreatePayload = {
      subject_label: form.subject_label.trim(),
      age,
      notes: form.notes.trim() || null,
    };

    setSaving(true);
    setFormError("");
    setNotice(null);

    try {
      if (editingPatient) {
        const updatePayload: PatientUpdatePayload = {
          ...payload,
        };

        const updated = await updatePatient(
          editingPatient.id,
          updatePayload,
        );

        setPatients((previous) =>
          previous.map((patient) =>
            patient.id === updated.id
              ? updated
              : patient,
          ),
        );

        setNotice({
          type: "success",
          message: "Data pasien berhasil diperbarui.",
        });
      } else {
        const created = await createPatient(payload);

        setPatients((previous) => [
          created,
          ...previous,
        ]);

        setNotice({
          type: "success",
          message: `Pasien ${created.patient_code} berhasil dibuat.`,
        });
      }

      setFormOpen(false);
      setEditingPatient(null);
      setForm(EMPTY_FORM);

      await loadPatients();
    } catch (error) {
      setFormError(getErrorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  /* =====================================================
     DETAIL
  ===================================================== */

  function openDetail(patient: PatientSummary) {
    setFormOpen(false);
    setEditingPatient(null);
    setSelectedPatient(patient);
  }

  /* =====================================================
     PAGE
  ===================================================== */

  return (
    <div className="space-y-6">

      {/* HEADER */}

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
            Workspace / Data Management
          </p>

          <h1 className="mt-2 text-2xl font-bold text-slate-900">
            Patient Management
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Kelola data subjek penelitian dan informasi pasien.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void loadPatients()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={loading ? "animate-spin" : ""}
            />
            Refresh
          </button>

          {canManagePatients && (
            <button
              type="button"
              onClick={openCreateForm}
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              <Plus size={17} />
              Tambah Pasien
            </button>
          )}
        </div>
      </div>

      {/* NOTICE */}

      {notice && (
        <div
          role={notice.type === "error" ? "alert" : "status"}
          className={`flex items-start gap-3 rounded-xl border p-4 ${
            notice.type === "error"
              ? "border-red-200 bg-red-50 text-red-800"
              : "border-emerald-200 bg-emerald-50 text-emerald-800"
          }`}
        >
          {notice.type === "error" ? (
            <AlertCircle size={19} />
          ) : (
            <CheckCircle2 size={19} />
          )}

          <p className="text-sm">{notice.message}</p>
        </div>
      )}

      {/* FORM */}

      {formOpen && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-5 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                {editingPatient
                  ? "Edit Data Pasien"
                  : "Tambah Pasien Baru"}
              </h2>

              <p className="mt-1 text-sm text-slate-500">
                Patient code dibuat otomatis oleh backend.
              </p>
            </div>

            <button
              type="button"
              onClick={closeForm}
              disabled={saving}
              aria-label="Tutup formulir"
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
            >
              <X size={19} />
            </button>
          </div>

          {formError && (
            <div
              role="alert"
              className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
            >
              {formError}
            </div>
          )}

          <form
            onSubmit={handleSubmit}
            className="space-y-4"
          >
            {editingPatient && (
              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">
                  Patient code
                </label>

                <input
                  value={editingPatient.patient_code ?? ""}
                  disabled
                  className="w-full rounded-xl border border-slate-200 bg-slate-100 px-3 py-2.5 text-sm text-slate-500"
                />
              </div>
            )}

            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">
                  Subject label *
                </label>

                <input
                  value={form.subject_label}
                  onChange={(event) =>
                    updateForm(
                      "subject_label",
                      event.target.value,
                    )
                  }
                  placeholder="Contoh: Research Subject 001"
                  minLength={2}
                  maxLength={150}
                  required
                  disabled={saving}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-100"
                />
              </div>

              <div>
                <label className="mb-1 block text-sm font-medium text-slate-700">
                  Age
                </label>

                <input
                  type="number"
                  min={0}
                  max={120}
                  step={1}
                  value={form.age}
                  onChange={(event) =>
                    updateForm("age", event.target.value)
                  }
                  placeholder="Usia pasien"
                  disabled={saving}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-100"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Research notes
              </label>

              <textarea
                value={form.notes}
                onChange={(event) =>
                  updateForm("notes", event.target.value)
                }
                maxLength={5000}
                rows={4}
                placeholder="Catatan penelitian (opsional)"
                disabled={saving}
                className="w-full resize-y rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-100 disabled:bg-slate-100"
              />

              <p className="mt-1 text-right text-xs text-slate-400">
                {form.notes.length}/5000 karakter
              </p>
            </div>

            <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-4">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                {saving ? (
                  <Loader2 size={17} className="animate-spin" />
                ) : (
                  <CheckCircle2 size={17} />
                )}

                {saving
                  ? "Menyimpan..."
                  : "Simpan"}
              </button>

              <button
                type="button"
                onClick={closeForm}
                disabled={saving}
                className="rounded-xl border border-slate-200 px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Batal
              </button>
            </div>
          </form>
        </section>
      )}

      {/* DETAIL PANEL */}

      {selectedPatient && (
        <section className="rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Detail Pasien
              </h2>

              <p className="text-sm text-slate-500">
                Informasi data subjek penelitian.
              </p>
            </div>

            <button
              type="button"
              onClick={() => setSelectedPatient(null)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              aria-label="Tutup detail"
            >
              <X size={19} />
            </button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <DetailItem
              label="Patient code"
              value={selectedPatient.patient_code}
            />

            <DetailItem
              label="Subject label"
              value={getPatientLabel(selectedPatient)}
            />

            <DetailItem
              label="Age"
              value={
                selectedPatient.age === null ||
                selectedPatient.age === undefined
                  ? "-"
                  : `${selectedPatient.age} tahun`
              }
            />

            <DetailItem
              label="Created"
              value={formatDate(selectedPatient.created_at)}
            />

            <DetailItem
              label="Last updated"
              value={formatDate(selectedPatient.updated_at)}
            />
          </div>

          <div className="mt-4">
            <p className="text-xs font-semibold uppercase text-slate-500">
              Research notes
            </p>

            <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">
              {selectedPatient.notes || "Tidak ada catatan."}
            </p>
          </div>

          {canManagePatients && (
            <button
              type="button"
              onClick={() => openEditForm(selectedPatient)}
              className="mt-5 inline-flex items-center gap-2 rounded-xl border border-emerald-200 px-4 py-2.5 text-sm font-semibold text-emerald-800 hover:bg-emerald-50"
            >
              <Pencil size={16} />
              Edit Pasien
            </button>
          )}
        </section>
      )}

      {/* PATIENT TABLE */}

      <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-5">
          <div>
            <h2 className="font-bold text-slate-900">
              Patient Records
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              {patients.length} data pasien tersedia sesuai hak akses.
            </p>
          </div>

          <div className="relative w-full sm:max-w-xs">
            <Search
              size={17}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
            />

            <input
              value={query}
              onChange={(event) =>
                setQuery(event.target.value)
              }
              placeholder="Cari pasien..."
              className="w-full rounded-xl border border-slate-200 py-2.5 pl-10 pr-3 text-sm outline-none focus:border-emerald-600"
            />
          </div>
        </div>

        {loading ? (
          <div className="flex min-h-48 items-center justify-center gap-3 text-sm text-slate-500">
            <Loader2 size={20} className="animate-spin" />
            Memuat data pasien...
          </div>
        ) : filteredPatients.length === 0 ? (
          <div className="flex min-h-56 flex-col items-center justify-center p-8 text-center">
            <Users size={36} className="text-slate-300" />

            <h3 className="mt-3 font-semibold text-slate-800">
              {query
                ? "Pasien tidak ditemukan"
                : "Belum ada data pasien"}
            </h3>

            <p className="mt-1 max-w-md text-sm text-slate-500">
              {query
                ? "Coba gunakan kata pencarian lain."
                : "Tambahkan pasien untuk mulai mengelola data MRI."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-4">Patient code</th>
                  <th className="px-5 py-4">Subject label</th>
                  <th className="px-5 py-4">Age</th>
                  <th className="px-5 py-4">Created</th>
                  <th className="px-5 py-4 text-right">Actions</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-slate-100">
                {filteredPatients.map((patient) => (
                  <tr
                    key={patient.id}
                    className="hover:bg-slate-50"
                  >
                    <td className="px-5 py-4 font-semibold text-slate-800">
                      {patient.patient_code || "-"}
                    </td>

                    <td className="px-5 py-4 text-slate-700">
                      {getPatientLabel(patient)}
                    </td>

                    <td className="px-5 py-4 text-slate-600">
                      {patient.age ?? "-"}
                    </td>

                    <td className="px-5 py-4 text-slate-600">
                      {formatDate(patient.created_at)}
                    </td>

                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          title="Lihat detail"
                          onClick={() => openDetail(patient)}
                          className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100"
                        >
                          <Eye size={16} />
                        </button>

                        {canManagePatients && (
                          <button
                            type="button"
                            title="Edit pasien"
                            onClick={() => openEditForm(patient)}
                            className="rounded-lg border border-emerald-200 p-2 text-emerald-700 hover:bg-emerald-50"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function DetailItem({
  label,
  value,
}: {
  label: string;
  value?: string | number | null;
}) {
  return (
    <div className="rounded-xl bg-slate-50 p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
        {label}
      </p>

      <p className="mt-1 break-words text-sm font-semibold text-slate-800">
        {value ?? "-"}
      </p>
    </div>
  );
}
