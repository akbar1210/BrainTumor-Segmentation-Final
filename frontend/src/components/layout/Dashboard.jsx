
import {
  Users,
  Image,
  Brain,
  Activity,
  ArrowUpRight,
  Clock3,
  Database,
  ShieldCheck,
} from "lucide-react";

const stats = [
  { label: "Total Patients", value: "0", icon: Users },
  { label: "MRI Images", value: "0", icon: Image },
  { label: "Segmentation Runs", value: "0", icon: Brain },
  { label: "Completed Analysis", value: "0", icon: Activity },
];

const models = [
  {
    name: "Attention U-Net",
    file: ".keras",
    size: "384 × 384",
    framework: "TensorFlow / Keras",
  },
  {
    name: "YOLO11-Seg",
    file: ".pt",
    size: "640 × 640",
    framework: "PyTorch / Ultralytics",
  },
];

export default function Dashboard() {
  return (
    <div className="space-y-7">
      <section className="rounded-2xl bg-gradient-to-r from-[#174E35] to-[#327858] p-7 text-white sm:p-9">
        <p className="text-sm text-green-100">Welcome to your research workspace</p>

        <h1 className="mt-3 text-2xl font-bold sm:text-3xl">
          BrainTumor-Segmentation
        </h1>

        <p className="mt-3 max-w-2xl text-sm leading-6 text-green-50/90">
          A research platform for 2D brain MRI segmentation using
          Attention U-Net and YOLO11-Seg deep learning models.
        </p>

        <div className="mt-6 flex flex-wrap gap-3">
          <a
            href="/segmentation"
            className="rounded-xl bg-white px-5 py-3 text-sm font-semibold text-[#174E35] hover:bg-green-50"
          >
            Open Workspace
            <ArrowUpRight className="ml-2 inline" size={16} />
          </a>

          <a
            href="/upload"
            className="rounded-xl border border-white/30 px-5 py-3 text-sm font-semibold hover:bg-white/10"
          >
            Upload MRI
          </a>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((item) => {
          const Icon = item.icon;

          return (
            <div
              key={item.label}
              className="rounded-2xl border border-[#E5ECE5] bg-white p-5 shadow-sm"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm text-gray-500">{item.label}</p>
                <div className="rounded-xl bg-[#EAF4EC] p-3 text-[#287456]">
                  <Icon size={20} />
                </div>
              </div>

              <h2 className="mt-4 text-3xl font-bold text-[#174E35]">
                {item.value}
              </h2>

              <p className="mt-2 text-xs text-gray-400">
                No records connected yet
              </p>
            </div>
          );
        })}
      </section>

      <section className="grid gap-5 xl:grid-cols-3">
        <div className="rounded-2xl border border-[#E5ECE5] bg-white p-6 xl:col-span-2">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-[#174E35]">Model Registry Overview</h3>
            <Database size={20} className="text-[#287456]" />
          </div>

          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            {models.map((model) => (
              <div
                key={model.name}
                className="rounded-xl border border-[#E3ECE4] bg-[#F8FBF8] p-5"
              >
                <div className="flex items-center justify-between">
                  <Brain className="text-[#287456]" size={25} />
                  <span className="rounded-lg bg-[#E4F1E6] px-3 py-1 text-xs font-semibold text-[#287456]">
                    Configuration
                  </span>
                </div>

                <h4 className="mt-4 font-bold text-[#174E35]">{model.name}</h4>
                <p className="mt-2 text-sm text-gray-500">
                  Input: {model.size}
                </p>
                <p className="text-sm text-gray-500">
                  Format: {model.file}
                </p>
                <p className="mt-3 text-xs text-gray-400">{model.framework}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-[#E5ECE5] bg-white p-6">
          <h3 className="font-bold text-[#174E35]">System Status</h3>

          <div className="mt-5 space-y-5">
            <div className="flex items-center gap-3">
              <Activity className="text-[#287456]" />
              <div>
                <p className="text-sm font-semibold">Frontend</p>
                <p className="text-xs text-gray-400">Running locally</p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <Database className="text-gray-400" />
              <div>
                <p className="text-sm font-semibold">Supabase</p>
                <p className="text-xs text-gray-400">Integration pending</p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <ShieldCheck className="text-gray-400" />
              <div>
                <p className="text-sm font-semibold">Authentication</p>
                <p className="text-xs text-gray-400">Setup pending</p>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <Clock3 className="text-gray-400" />
              <div>
                <p className="text-sm font-semibold">Inference Engine</p>
                <p className="text-xs text-gray-400">Integration pending</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="rounded-xl border border-[#DCE9DE] bg-[#EDF5EF] p-4 text-sm text-[#315E40]">
        <strong>Research notice:</strong> This platform is intended for
        research and educational purposes. Results require appropriate
        validation and must not be treated as definitive medical diagnoses.
      </div>
    </div>
  );
}
