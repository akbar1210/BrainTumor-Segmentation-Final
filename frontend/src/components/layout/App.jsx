
import { BrowserRouter, Routes, Route } from "react-router-dom";
import MainLayout from "./components/layout/MainLayout";
import Dashboard from "./pages/Dashboard";
import { ModulePage } from "./pages/ModulePages";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<MainLayout />}>
          <Route path="/" element={<Dashboard />} />

          <Route path="/patients" element={<ModulePage module="patients" />} />
          <Route path="/upload" element={<ModulePage module="upload" />} />
          <Route path="/preprocessing" element={<ModulePage module="preprocessing" />} />

          <Route path="/segmentation" element={<ModulePage module="segmentation" />} />
          <Route path="/refinement" element={<ModulePage module="refinement" />} />
          <Route path="/polygon" element={<ModulePage module="polygon" />} />
          <Route path="/comparison" element={<ModulePage module="comparison" />} />
          <Route path="/history" element={<ModulePage module="history" />} />

          <Route path="/quality-control" element={<ModulePage module="quality" />} />
          <Route path="/analytics" element={<ModulePage module="analytics" />} />
          <Route path="/models" element={<ModulePage module="models" />} />
          <Route path="/settings" element={<ModulePage module="settings" />} />

          <Route
            path="*"
            element={
              <div className="rounded-2xl bg-white p-10 text-center">
                <h1 className="text-2xl font-bold text-[#174E35]">
                  404 - Page Not Found
                </h1>
                <a href="/" className="mt-4 inline-block text-green-700">
                  Return to Dashboard
                </a>
              </div>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
