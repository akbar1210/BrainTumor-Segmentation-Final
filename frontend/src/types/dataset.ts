export interface DatasetImage {
  id: string;
  image_id: string;
  sha256: string;
  original_filename: string;
  file_size: number;
  width: number;
  height: number;
  position: number;
  created_at: string;
}

export interface DatasetVersion {
  id: string;
  dataset_id: string;
  version_number: number;
  changelog: string | null;
  created_by_id: string | null;
  created_at: string;
  images: DatasetImage[];
}

export interface Dataset {
  id: string;
  owner_id: string | null;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
  versions: DatasetVersion[];
}

export interface DatasetListItem {
  id: string;
  owner_id: string | null;
  name: string;
  description: string | null;
  latest_version_number: number;
  image_count: number;
  created_at: string;
}

export interface DatasetCreatePayload {
  name: string;
  description?: string;
  image_ids: string[];
}

export interface DatasetVersionCreatePayload {
  changelog?: string;
  image_ids: string[];
}
