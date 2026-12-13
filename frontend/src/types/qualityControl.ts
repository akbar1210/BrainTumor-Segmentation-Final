
export type QualityReviewStatus =
  | "pending"
  | "approved"
  | "rejected";

export type QualityReviewDecisionStatus =
  | "approved"
  | "rejected";

export interface QualityReviewQueueItem {
  result_id: string;
  image_id: string;

  patient_code: string;
  subject_label: string;

  original_filename: string;

  model_name: string;
  result_type: string;

  version: number;

  width: number;
  height: number;

  status: QualityReviewStatus;

  reviewer_id: string | null;
  reviewer_notes: string | null;
  reviewed_at: string | null;

  created_at: string;
  updated_at: string;
}

export interface QualityReviewEvent {
  id: string;
  actor_id: string | null;

  previous_status: QualityReviewStatus | null;
  new_status: QualityReviewStatus;

  segmentation_version: number;

  notes: string | null;
  created_at: string;
}

export interface QualityReviewDetail
  extends QualityReviewQueueItem {
  events: QualityReviewEvent[];
}

export interface QualityReviewSummary {
  total: number;
  pending: number;
  approved: number;
  rejected: number;
}

export interface QualityReviewDecision {
  status: QualityReviewDecisionStatus;
  notes?: string | null;
}
