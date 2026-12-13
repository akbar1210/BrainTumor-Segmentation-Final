
import { apiClient } from "./api";

import type {
  Dataset,
  DatasetCreatePayload,
  DatasetListItem,
  DatasetVersion,
  DatasetVersionCreatePayload,
} from "../types/dataset";


export type DatasetIntegrityStatus =
  | "matched"
  | "mismatched"
  | "missing"
  | "unverifiable";


export interface DatasetIntegrityFile {
  image_id: string;
  original_filename: string;
  position?: number | null;
  stored_checksum: string | null;
  actual_checksum: string | null;
  status: DatasetIntegrityStatus;
  message?: string | null;
}


export interface DatasetIntegritySummary {
  total: number;
  matched: number;
  mismatched: number;
  missing: number;
  unverifiable: number;
}


export interface DatasetIntegrityResponse {
  dataset_id: string;
  version_id: string;
  version_number: number;
  verified_at: string;
  integrity_ok: boolean;
  summary: DatasetIntegritySummary;
  files: DatasetIntegrityFile[];
}


export const datasetApi = {
  async list(): Promise<DatasetListItem[]> {
    const response = await apiClient.get<DatasetListItem[]>(
      "/datasets",
    );

    return response.data;
  },


  async detail(
    datasetId: string,
  ): Promise<Dataset> {
    const response = await apiClient.get<Dataset>(
      `/datasets/${datasetId}`,
    );

    return response.data;
  },


  async create(
    payload: DatasetCreatePayload,
  ): Promise<Dataset> {
    const response = await apiClient.post<Dataset>(
      "/datasets",
      payload,
    );

    return response.data;
  },


  async createVersion(
    datasetId: string,
    payload: DatasetVersionCreatePayload,
  ): Promise<DatasetVersion> {
    const response = await apiClient.post<DatasetVersion>(
      `/datasets/${datasetId}/versions`,
      payload,
    );

    return response.data;
  },


  async verifyVersion(
    datasetId: string,
    versionId: string,
  ): Promise<DatasetIntegrityResponse> {
    const response = await apiClient.post<DatasetIntegrityResponse>(
      `/datasets/${datasetId}/versions/${versionId}/verify`,
    );

    return response.data;
  },
};
