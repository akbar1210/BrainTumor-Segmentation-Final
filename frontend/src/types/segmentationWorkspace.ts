
export type SegmentationModel =
  | "attention_unet"
  | "yolo11_seg";

export type SegmentationTool =
  | "brush"
  | "eraser"
  | "pan";

export type TumorClass =
  | "background"
  | "glioma"
  | "meningioma"
  | "pituitary";

export interface SegmentationClassInfo {
  id: number;
  name: TumorClass;
  label: string;
  color: string;
  visible: boolean;
}

export interface SegmentationImage {
  id: string;
  patient_id: string;
  filename: string;
  image_url: string;
  width: number;
  height: number;
}

export interface SegmentationPrediction {
  model: SegmentationModel;
  image_id: string;
  width: number;
  height: number;
  mask: number[][];
  probabilities?: number[][][];
  confidence?: number;
  inference_time_ms?: number;
  created_at?: string;
}

export interface SegmentationResult {
  id?: string;
  image_id: string;
  model: SegmentationModel;
  mask: number[][];
  width: number;
  height: number;
  threshold: number;
  confidence: number;
  created_at?: string;
}

export interface SegmentationWorkspaceState {
  selectedImage: SegmentationImage | null;
  selectedModel: SegmentationModel;
  prediction: SegmentationPrediction | null;
  mask: number[][];
  threshold: number;
  confidence: number;
  opacity: number;
  zoom: number;
  activeTool: SegmentationTool;
  brushSize: number;
  activeClass: number;
  isDirty: boolean;
}

export interface SegmentationInferenceRequest {
  image_id: string;
  model: SegmentationModel;
  threshold?: number;
  confidence?: number;
}

export interface SegmentationSaveRequest {
  image_id: string;
  model: SegmentationModel;
  mask: number[][];
  width: number;
  height: number;
  threshold: number;
  confidence: number;
}
