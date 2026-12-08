import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload, RefreshCw, XCircle, Cpu, Download } from "lucide-react";
import { apiRequest, getAuthToken } from "../../services/api";
import { StatusBadge } from "../../components/StatusBadge";

export function ImportsAndIndexPage({ mode }: { mode: "imports" | "index" }) {
  const qc = useQueryClient();
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [imagesDir, setImagesDir] = useState("");
  const [batchSize, setBatchSize] = useState(250);
  const [dirPath, setDirPath] = useState("");
  const [uploading, setUploading] = useState(false);

  const { data: jobs } = useQuery({
    queryKey: ["import-jobs"],
    queryFn: () => apiRequest<any[]>("/imports"),
    refetchInterval: 2500,
  });

  const { data: idxStatus, refetch: refetchIdx } = useQuery({
    queryKey: ["biometric-index-status"],
    queryFn: () => apiRequest<any>("/biometric-index/status"),
  });

  const handleUploadCsv = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", csvFile);
      if (imagesDir.trim()) fd.append("images_dir", imagesDir.trim());
      fd.append("batch_size", String(batchSize));
      await apiRequest("/imports/upload-csv", { method: "POST", body: fd });
      setCsvFile(null);
      qc.invalidateQueries({ queryKey: ["import-jobs"] });
    } finally {
      setUploading(false);
    }
  };

  const handleStartDirImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!dirPath.trim()) return;
    await apiRequest("/imports/start", {
      method: "POST",
      body: JSON.stringify({
        job_type: "DIRECTORY",
        source_path: dirPath.trim(),
        batch_size: batchSize,
      }),
    });
    setDirPath("");
    qc.invalidateQueries({ queryKey: ["import-jobs"] });
  };

  const handleDownloadErrors = async (jobId: string) => {
    const token = getAuthToken();
    const res = await fetch(`http://127.0.0.1:8742/api/v1/imports/${jobId}/errors.csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `import_${jobId}_errors.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      {mode === "index" && idxStatus && (
        <div className="janus-panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Cpu className="w-5 h-5 text-[#54B6D0]" />
              <h2 className="text-sm font-semibold">Biometric Vector Index Monitor</h2>
            </div>
            <div className="flex gap-2">
              <button
                onClick={async () => {
                  await apiRequest("/biometric-index/retry-failed", { method: "POST" });
                  refetchIdx();
                }}
                className="janus-btn-secondary text-xs"
              >
                Retry Failed
              </button>
              <button
                onClick={async () => {
                  await apiRequest("/biometric-index/rebuild", { method: "POST" });
                  refetchIdx();
                }}
                className="janus-btn-primary text-xs"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                Rebuild Vector Index
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
              <div className="text-[#94A2B2]">Vectors in Index</div>
              <div className="text-lg font-mono font-semibold mt-1">{idxStatus.vectors_in_index}</div>
            </div>
            <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
              <div className="text-[#94A2B2]">Indexed / Pending</div>
              <div className="text-lg font-mono font-semibold mt-1">
                {idxStatus.biometric_indexed} / {idxStatus.biometric_pending}
              </div>
            </div>
            <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
              <div className="text-[#94A2B2]">Failed / Review</div>
              <div className="text-lg font-mono font-semibold mt-1">
                {idxStatus.biometric_failed} / {idxStatus.biometric_requires_review}
              </div>
            </div>
            <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
              <div className="text-[#94A2B2]">Consistency</div>
              <div className="mt-1">
                <StatusBadge value={idxStatus.consistent ? "ACTIVE" : "FAILED"} />
              </div>
            </div>
          </div>

          {idxStatus.model && (
            <div className="p-3 rounded bg-[#0D1219] border border-[#273442] text-xs font-mono text-[#94A2B2]">
              Model: <span className="text-[#E8EDF3]">{idxStatus.model.model_name}</span> (
              {idxStatus.model.model_version}) · Dim: {idxStatus.model.embedding_dim} · Detector:{" "}
              {idxStatus.model.detector}
              {idxStatus.model.is_fallback_descriptor && (
                <span className="text-[#E6B35B] ml-2">
                  [Fallback HOG Descriptor Active — Place ONNX model in models/recognition/ for neural embeddings]
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {mode === "imports" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <form onSubmit={handleUploadCsv} className="janus-panel p-5 space-y-3">
            <h3 className="text-sm font-semibold">CSV / Excel Batch Import</h3>
            <p className="text-xs text-[#94A2B2]">
              Streaming, checkpointed background import with duplicate SHA-256 and National ID detection.
            </p>
            <div>
              <label className="block text-xs text-[#94A2B2] mb-1">CSV or XLSX File</label>
              <input
                type="file"
                accept=".csv,.xlsx"
                required
                onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                className="text-xs text-[#94A2B2]"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Images Base Directory</label>
                <input
                  value={imagesDir}
                  onChange={(e) => setImagesDir(e.target.value)}
                  placeholder="C:\data\photos"
                  className="janus-input font-mono text-xs"
                />
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Batch Size</label>
                <input
                  type="number"
                  min={10}
                  max={2000}
                  value={batchSize}
                  onChange={(e) => setBatchSize(Number(e.target.value))}
                  className="janus-input font-mono"
                />
              </div>
            </div>
            <button type="submit" disabled={uploading} className="janus-btn-primary text-xs">
              <Upload className="w-3.5 h-3.5" />
              {uploading ? "Starting..." : "Start Streaming Import"}
            </button>
          </form>

          <form onSubmit={handleStartDirImport} className="janus-panel p-5 space-y-3">
            <h3 className="text-sm font-semibold">Image Directory Import</h3>
            <p className="text-xs text-[#94A2B2]">
              Import a directory of facial photographs using filenames as initial identity references.
            </p>
            <div>
              <label className="block text-xs text-[#94A2B2] mb-1">Server/Local Directory Path</label>
              <input
                required
                value={dirPath}
                onChange={(e) => setDirPath(e.target.value)}
                placeholder="C:\datasets\faces"
                className="janus-input font-mono text-xs"
              />
            </div>
            <button type="submit" className="janus-btn-secondary text-xs">
              <Upload className="w-3.5 h-3.5" />
              Start Directory Import
            </button>
          </form>
        </div>
      )}

      {/* Import Jobs Table */}
      <div className="janus-panel overflow-hidden">
        <div className="px-4 py-3 border-b border-[#273442] text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
          Import Job Monitor
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
              <tr>
                <th className="px-4 py-2.5 font-mono">Job</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 font-mono">Processed / Total</th>
                <th className="px-4 py-2.5 font-mono">Success / Failed / Skipped</th>
                <th className="px-4 py-2.5 font-mono">Rate</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#273442]">
              {!jobs?.length ? (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-[#94A2B2]">
                    No import jobs recorded.
                  </td>
                </tr>
              ) : (
                jobs.map((j) => (
                  <tr key={j.id} className="hover:bg-[#17222E]/60">
                    <td className="px-4 py-2.5 font-mono text-[#54B6D0]">{j.id.slice(0, 8)}</td>
                    <td className="px-4 py-2.5 font-mono">{j.job_type}</td>
                    <td className="px-4 py-2.5"><StatusBadge value={j.status} /></td>
                    <td className="px-4 py-2.5 font-mono">
                      {j.processed_records} / {j.total_records}
                    </td>
                    <td className="px-4 py-2.5 font-mono">
                      <span className="text-[#53C99A]">{j.success_count}</span> /{" "}
                      <span className="text-[#D96D76]">{j.failed_count}</span> /{" "}
                      <span className="text-[#E6B35B]">{j.skipped_count}</span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[#94A2B2]">
                      {j.rate_per_sec ? `${j.rate_per_sec}/s` : "-"}
                    </td>
                    <td className="px-4 py-2.5 text-right space-x-2">
                      {j.status === "RUNNING" && (
                        <button
                          onClick={() => apiRequest(`/imports/${j.id}/cancel`, { method: "POST" })}
                          className="text-[#D96D76] hover:underline inline-flex items-center gap-1"
                        >
                          <XCircle className="w-3.5 h-3.5" /> Cancel
                        </button>
                      )}
                      {(j.failed_count > 0 || j.skipped_count > 0) && (
                        <button
                          onClick={() => handleDownloadErrors(j.id)}
                          className="text-[#54B6D0] hover:underline inline-flex items-center gap-1"
                        >
                          <Download className="w-3.5 h-3.5" /> Errors CSV
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
