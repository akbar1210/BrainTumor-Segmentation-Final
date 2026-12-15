
import { apiClient } from "./api";

export interface CreatePatientPayload {
  subject_label: string;
  age?: number | null;
  notes?: string | null;
}

export interface PatientResponse {
  id: string;
  patient_code: string;
  subject_label: string;
  age?: number | null;
  notes?: string | null;
}

export interface MRIUploadResponse {
  id: string;
  patient_id?: string;
  original_filename?: string;
  file_name?: string;
  filename?: string;
  mime_type?: string;
  width?: number;
  height?: number;
  slice_number?: number;
  file_size?: number;
  created_at?: string;
}

export async function createPatient(
  payload: CreatePatientPayload,
): Promise<PatientResponse> {
  const response = await apiClient.post<PatientResponse>(
    "/patients/",
    payload,
  );

  return response.data;
}


export async function uploadMRI(
  patientId: string,
  sliceNumber: number,
  file: File,
): Promise<MRIUploadResponse> {
  const formData = new FormData();

  formData.append("patient_id", patientId);
  formData.append("slice_number", String(sliceNumber));
  formData.append("file", file);

  const response = await apiClient.post<MRIUploadResponse>(
    "/mri/upload",
    formData,
    {
      headers: {
        "Content-Type": undefined,
      },
    },
  );

  return response.data;
}

/**
 * Fetch an authenticated preview of an MRI already stored by the backend.
 * The API streams the object from private storage; no public bucket URL is exposed.
 */
export async function getMRIPreview(
  imageId: string,
): Promise<Blob> {
  const response = await apiClient.get<Blob>(
    `/mri/${encodeURIComponent(imageId)}/preview`,
    { responseType: "blob" },
  );

  return response.data;
}
