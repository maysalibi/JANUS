import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Download, Eye, Printer } from "lucide-react";
import { apiRequest, getAuthToken } from "../../services/api";

export function ReportsPage({ fixedCaseId }: { fixedCaseId?: string }) {
  const qc = useQueryClient();
  const [reportType, setReportType] = useState(
    fixedCaseId ? "COMPLETE_INVESTIGATION" : "ADMIN_ACTIVITY"
  );
  const [caseId, setCaseId] = useState(fixedCaseId || "");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);

  const activeCaseId = fixedCaseId || caseId;

  const { data: cases } = useQuery({
    queryKey: ["cases-rep"],
    queryFn: () => apiRequest<any[]>("/cases"),
    enabled: !fixedCaseId,
  });

  const { data: reports } = useQuery({
    queryKey: ["reports", activeCaseId],
    queryFn: () =>
      apiRequest<any[]>(activeCaseId ? `/reports?case_id=${activeCaseId}` : "/reports"),
  });

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    try {
      await apiRequest("/reports/generate", {
        method: "POST",
        body: JSON.stringify({
          report_type: reportType,
          case_id: activeCaseId || null,
        }),
      });
      qc.invalidateQueries({ queryKey: ["reports"] });
    } finally {
      setGenerating(false);
    }
  };

  const fetchPdfBlobUrl = async (reportId: string): Promise<string> => {
    const token = getAuthToken();
    const res = await fetch(`http://127.0.0.1:8742/api/v1/reports/${reportId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  };

  const handlePreview = async (reportId: string) => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const url = await fetchPdfBlobUrl(reportId);
    setPreviewUrl(url);
  };

  const handleDownload = async (reportId: string, ref: string) => {
    const url = await fetchPdfBlobUrl(reportId);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${ref}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <form onSubmit={handleGenerate} className="janus-panel p-4 grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
        <div>
          <label className="block text-xs text-[#94A2B2] mb-1">Report Type</label>
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="janus-input"
          >
            <option value="COMPLETE_INVESTIGATION">Complete Investigation Report</option>
            <option value="EVIDENCE_INVENTORY">Evidence Inventory Report</option>
            <option value="TECHNICAL_BIOMETRIC">Technical Biometric Analysis Report</option>
            <option value="CASE_ACTIVITY">Case Activity Report</option>
            {!fixedCaseId && (
              <>
                <option value="ADMIN_ACTIVITY">Administrative Activity Report</option>
                <option value="IMPORT_DATABASE">Import & Database Report</option>
              </>
            )}
          </select>
        </div>
        {!fixedCaseId && (
          <div>
            <label className="block text-xs text-[#94A2B2] mb-1">Investigation Case (for case reports)</label>
            <select
              value={caseId}
              onChange={(e) => setCaseId(e.target.value)}
              className="janus-input"
            >
              <option value="">-- Global / None --</option>
              {cases?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.case_number} — {c.title}
                </option>
              ))}
            </select>
          </div>
        )}
        <button type="submit" disabled={generating} className="janus-btn-primary text-xs">
          <FileText className="w-4 h-4" />
          {generating ? "Generating A4 PDF..." : "Generate PDF Report"}
        </button>
      </form>

      <div className="janus-panel overflow-hidden">
        <table className="w-full text-xs text-left">
          <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
            <tr>
              <th className="px-4 py-2.5 font-mono">Report Ref</th>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5 font-mono">SHA-256</th>
              <th className="px-4 py-2.5 font-mono">Generated</th>
              <th className="px-4 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#273442]">
            {!reports?.length ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-[#94A2B2]">
                  No reports generated yet.
                </td>
              </tr>
            ) : (
              reports.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-2.5 font-mono text-[#54B6D0]">{r.report_ref}</td>
                  <td className="px-4 py-2.5">{r.report_type}</td>
                  <td className="px-4 py-2.5 font-code text-[#94A2B2]">{r.sha256_hash.slice(0, 16)}...</td>
                  <td className="px-4 py-2.5 font-mono text-[#94A2B2]">
                    {new Date(r.generated_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5 text-right space-x-3">
                    <button
                      onClick={() => handlePreview(r.id)}
                      className="text-[#54B6D0] hover:underline inline-flex items-center gap-1"
                    >
                      <Eye className="w-3.5 h-3.5" /> Preview
                    </button>
                    <button
                      onClick={() => handleDownload(r.id, r.report_ref)}
                      className="text-[#53C99A] hover:underline inline-flex items-center gap-1"
                    >
                      <Download className="w-3.5 h-3.5" /> Download
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {previewUrl && (
        <div className="janus-panel p-4 space-y-2">
          <div className="flex justify-between items-center">
            <span className="text-xs font-semibold">PDF Preview (A4)</span>
            <button
              onClick={() => window.print()}
              className="janus-btn-secondary py-1 px-2.5 text-xs"
            >
              <Printer className="w-3.5 h-3.5" /> Print
            </button>
          </div>
          <iframe src={previewUrl} className="w-full h-[540px] rounded border border-[#273442] bg-white" />
        </div>
      )}
    </div>
  );
}
