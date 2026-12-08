import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload, ShieldCheck, FileVideo, Image as ImageIcon } from "lucide-react";
import { apiRequest, ApiError } from "../../services/api";
import { StatusBadge } from "../../components/StatusBadge";

export function EvidencePage({ fixedCaseId }: { fixedCaseId?: string }) {
  const qc = useQueryClient();
  const [caseId, setCaseId] = useState(fixedCaseId || "");
  const [cameraId, setCameraId] = useState("");
  const [sourceDesc, setSourceDesc] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [verifyMsg, setVerifyMsg] = useState<string | null>(null);

  const activeCaseId = fixedCaseId || caseId;

  const { data: cases } = useQuery({
    queryKey: ["cases-list-select"],
    queryFn: () => apiRequest<any[]>("/cases"),
    enabled: !fixedCaseId,
  });

  const { data: evidenceList } = useQuery({
    queryKey: ["evidence", activeCaseId],
    queryFn: () =>
      apiRequest<any[]>(activeCaseId ? `/evidence?case_id=${activeCaseId}` : "/evidence"),
  });

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCaseId || !file) {
      setError("Select an investigation case and an evidence file.");
      return;
    }
    setError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("case_id", activeCaseId);
      if (cameraId) fd.append("camera_identifier", cameraId);
      if (sourceDesc) fd.append("source_description", sourceDesc);
      fd.append("file", file);
      await apiRequest("/evidence/upload", { method: "POST", body: fd });
      setFile(null);
      setCameraId("");
      setSourceDesc("");
      qc.invalidateQueries({ queryKey: ["evidence"] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleVerifyHash = async (evId: string) => {
    const res = await apiRequest<any>(`/evidence/${evId}/verify-hash`, { method: "POST" });
    setVerifyMsg(
      res.verified
        ? `SHA-256 Verified OK (${res.actual_sha256.slice(0, 16)}...)`
        : `INTEGRITY MISMATCH DETECTED!`
    );
  };

  return (
    <div className="space-y-4">
      <form onSubmit={handleUpload} className="janus-panel p-5 space-y-3">
        <h3 className="text-sm font-semibold">Digital Evidence Intake (Immutable Vault)</h3>
        {error && (
          <div className="p-2.5 rounded bg-[#D96D76]/10 border border-[#D96D76]/40 text-xs text-[#D96D76]">
            {error}
          </div>
        )}
        {verifyMsg && (
          <div className="p-2.5 rounded bg-[#53C99A]/10 border border-[#53C99A]/40 text-xs font-mono text-[#53C99A]">
            {verifyMsg}
          </div>
        )}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {!fixedCaseId && (
            <div>
              <label className="block text-xs text-[#94A2B2] mb-1">Investigation Case *</label>
              <select
                required
                value={caseId}
                onChange={(e) => setCaseId(e.target.value)}
                className="janus-input"
              >
                <option value="">-- Select Case --</option>
                {cases?.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.case_number} — {c.title}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label className="block text-xs text-[#94A2B2] mb-1">Camera / Source ID</label>
            <input
              value={cameraId}
              onChange={(e) => setCameraId(e.target.value)}
              placeholder="CAM-NORTH-04"
              className="janus-input font-mono"
            />
          </div>
          <div>
            <label className="block text-xs text-[#94A2B2] mb-1">Source Description</label>
            <input
              value={sourceDesc}
              onChange={(e) => setSourceDesc(e.target.value)}
              placeholder="Entrance CCTV recording"
              className="janus-input"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <input
            type="file"
            accept=".mp4,.avi,.mov,.mkv,.jpg,.jpeg,.png,.tif,.tiff,.bmp"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="text-xs text-[#94A2B2]"
          />
          <button type="submit" disabled={uploading} className="janus-btn-primary text-xs">
            <Upload className="w-3.5 h-3.5" />
            {uploading ? "Validating & Hashing..." : "Ingest Evidence"}
          </button>
        </div>
      </form>

      <div className="janus-panel overflow-hidden">
        <div className="px-4 py-3 border-b border-[#273442] text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
          Evidence Vault Inventory
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
              <tr>
                <th className="px-4 py-2.5 font-mono">Evidence Ref</th>
                <th className="px-4 py-2.5">File</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5 font-mono">Dimensions / Codec</th>
                <th className="px-4 py-2.5 font-mono">SHA-256</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Integrity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#273442]">
              {!evidenceList?.length ? (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-[#94A2B2]">
                    No evidence files stored.
                  </td>
                </tr>
              ) : (
                evidenceList.map((ev) => (
                  <tr key={ev.id} className="hover:bg-[#17222E]/60">
                    <td className="px-4 py-2.5 font-mono text-[#54B6D0]">{ev.evidence_ref}</td>
                    <td className="px-4 py-2.5">
                      <div className="flex items-center gap-2">
                        {ev.media_type === "VIDEO" ? (
                          <FileVideo className="w-4 h-4 text-[#8CAFC4]" />
                        ) : (
                          <ImageIcon className="w-4 h-4 text-[#53C99A]" />
                        )}
                        <span className="truncate max-w-[180px]">{ev.original_filename}</span>
                      </div>
                    </td>
                    <td className="px-4 py-2.5 font-mono">{ev.media_type}</td>
                    <td className="px-4 py-2.5 font-mono text-[#94A2B2]">
                      {ev.width}x{ev.height} ({ev.codec || "-"})
                    </td>
                    <td className="px-4 py-2.5 font-code text-[11px] text-[#94A2B2]">
                      {ev.sha256_hash.slice(0, 16)}...
                    </td>
                    <td className="px-4 py-2.5"><StatusBadge value={ev.status} /></td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        onClick={() => handleVerifyHash(ev.id)}
                        className="inline-flex items-center gap-1 text-[#53C99A] hover:underline"
                      >
                        <ShieldCheck className="w-3.5 h-3.5" /> Verify SHA-256
                      </button>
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
