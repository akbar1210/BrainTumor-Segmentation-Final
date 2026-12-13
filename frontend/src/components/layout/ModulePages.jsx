
import {
  Users,
  Upload,
  SlidersHorizontal,
  Brain,
  Scan,
  GitCompare,
  History,
  ShieldCheck,
  ChartNoAxesCombined,
  Database,
  Settings,
  Image,
  FileText,
  Plus,
  Search,
  ArrowRight,
} from "lucide-react";

const modules = {
  patients: {
    title: "Patient Management",
    description: "Manage research patient records and patient metadata.",
    icon: Users,
    features: ["Patient registration", "Automatic patient serial", "MRI records", "Research metadata"],
  },
  upload: {
    title: "MRI Upload",
    description: "Upload and manage 2D brain MRI images.",
    icon: Upload,
    features: ["MRI image upload", "Image validation", "Image preview", "Metadata management"],
  },
  preprocessing: {
    title: "Preprocessing",
    description: "Prepare MRI images using model-specific preprocessing.",
    icon: SlidersHorizontal,
    features: ["Attention U-Net: 384 × 384", "YOLO11-Seg: 640 × 640", "Normalization", "Image validation"],
  },
  segmentation: {
    title: "Segmentation Workspace",
    description: "Run and visualize deep learning segmentation results.",
    icon: Brain,
    features: ["Original MRI viewer", "Mask visualization", "Overlay viewer", "Model selection", "Run both models"],
  },
  refinement: {
    title: "Refinement Tools",
    description: "Refine segmentation predictions while preserving original results.",
    icon: SlidersHorizontal,
    features: ["Probability threshold", "YOLO confidence threshold", "Noise reduction", "Morphological operations"],
  },
  polygon: {
    title: "Polygon Editor",
    description: "Convert segmentation masks into editable polygon geometries.",
    icon: Scan,
    features: ["Mask-to-polygon conversion", "Vertex editing", "Area and perimeter", "GeoJSON export"],
  },
  comparison: {
    title: "Model Comparison",
    description: "Compare Attention U-Net and YOLO11-Seg outputs.",
    icon: GitCompare,
    features: ["Side-by-side results", "Inference time", "Per-class comparison", "Ground truth evaluation"],
  },
  history: {
    title: "Segmentation History",
    description: "Track all model executions and refinement versions.",
    icon: History,
    features: ["Automatic run ID", "Model version", "Refinement history", "Result restoration"],
  },
  quality: {
    title: "Quality Control",
    description: "Review and validate segmentation outputs.",
    icon: ShieldCheck,
    features: ["Ground truth comparison", "Geometry validation", "Reviewer approval", "Quality checklist"],
  },
  analytics: {
    title: "Analytics & Reports",
    description: "Analyze research metrics and generate reports.",
    icon: ChartNoAxesCombined,
    features: ["Dice Score", "IoU", "Precision and Recall", "Hausdorff Distance", "PDF reports"],
  },
  models: {
    title: "Model Registry",
    description: "Manage model files, versions, and inference configurations.",
    icon: Database,
    features: ["Attention U-Net registry", "YOLO11-Seg registry", "Model versioning", "Preprocessing configuration"],
  },
  settings: {
    title: "Settings",
    description: "Manage application configuration and user preferences.",
    icon: Settings,
    features: ["User profile", "Application preferences", "Access management", "System configuration"],
  },
};

export function ModulePage({ module }) {
  const data = modules[module];
  const Icon = data.icon;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="rounded-2xl bg-[#E4F1E6] p-4 text-[#287456]">
            <Icon size={28} />
          </div>

          <div>
            <h1 className="text-2xl font-bold text-[#174E35]">
              {data.title}
            </h1>
            <p className="mt-1 text-sm text-gray-500">
              {data.description}
            </p>
          </div>
        </div>

        {["patients", "upload"].includes(module) && (
          <button
            className="flex items-center gap-2 rounded-xl bg-[#174E35] px-4 py-3 text-sm font-semibold text-white hover:bg-[#287456]"
            onClick={() => window.alert("This feature will be connected in Stage 4.")}
          >
            <Plus size={17} />
            {module === "patients" ? "Add Patient" : "Upload MRI"}
          </button>
        )}
      </div>

      <div className="rounded-2xl border border-[#E4ECE5] bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-bold text-[#174E35]">Module Overview</h2>
          <span className="rounded-lg bg-[#EDF5EF] px-3 py-1 text-xs text-[#287456]">
            UI Initialized
          </span>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.features.map((feature, index) => (
            <div
              key={feature}
              className="flex items-center justify-between rounded-xl border border-[#E7EEE8] bg-[#F9FBF9] p-4"
            >
              <div className="flex items-center gap-3">
                <div className="rounded-lg bg-[#E5F1E7] p-2 text-[#287456]">
                  <ArrowRight size={16} />
                </div>
                <p className="text-sm font-medium text-gray-700">
                  {feature}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-[#E4ECE5] bg-white p-6">
        <div className="flex items-center gap-3">
          <Search className="text-[#287456]" size={20} />
          <h2 className="font-bold text-[#174E35]">Workspace</h2>
        </div>

        <div className="mt-6 flex min-h-56 flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#DDE9DF] bg-[#FAFCFA] p-8 text-center">
          <Image size={36} className="text-[#8EB69A]" />
          <h3 className="mt-4 font-semibold text-[#315E40]">
            No data available yet
          </h3>
          <p className="mt-2 max-w-md text-sm text-gray-500">
            This module is ready for integration. Data will appear here
            after the database and application services are connected.
          </p>
        </div>
      </div>
    </div>
  );
}
