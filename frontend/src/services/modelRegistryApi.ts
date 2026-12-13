import { apiClient } from "./api";

export interface ModelRegistryEntry {
  id: string;
  model_name: string;
  model_type: string;
  model_format: string;
  model_path: string;
  input_width: number;
  input_height: number;
  input_channels: number;
  preprocessing_config: string | null;
  class_mapping: string | null;
  output_config: string | null;
  is_active: boolean;
  created_at: string | null;
}

export async function getModelRegistry(): Promise<ModelRegistryEntry[]> {
  const response = await apiClient.get<ModelRegistryEntry[]>("/models/registry");
  return Array.isArray(response.data) ? response.data : [];
}

export async function registerDefaultModels(): Promise<{
  created: number;
  items: ModelRegistryEntry[];
}> {
  const response = await apiClient.post("/models/registry/register-defaults");
  return response.data;
}

export async function setModelRegistryActive(
  id: string,
  is_active: boolean,
): Promise<ModelRegistryEntry> {
  const response = await apiClient.patch<ModelRegistryEntry>(
    `/models/registry/${encodeURIComponent(id)}/active`,
    { is_active },
  );
  return response.data;
}
