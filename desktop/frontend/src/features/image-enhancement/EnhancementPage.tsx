import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Sliders, ZoomIn, ZoomOut, RotateCcw, AlertTriangle, ScanFace } from "lucide-react";
import { apiRequest } from "../../services/api";
import { AuthImage } from "../../components/AuthImage";

export function EnhancementPage({
  fixedCaseId,
  initialObsId,
  onSendToRecognition,
}: {
  fixedCaseId?: string;
  initialObsId?: string;
  onSendToRecognition?: (caseId: string, sourceType: "DERIVATIVE", sourceId: string) => void;
}) {
  const qc = useQueryClient();
  const [caseId, setCaseId] = useState(fixedCaseId || "");
  const [obsId, setObsId] = useState(initialObsId || "");
  const [brightness, setBrightness] = useState(0);
  const [contrast, setContrast] = useState(1.0);
  const [claheClip, setClaheClip] = useState(1.5);
  const [denoise, setDenoise] = useState(0);
  const [sharpen, setSharpen] = useState(0.2);
  const [normalize, setNormalize] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [result, setResult] = useState<any | null>(null);
  const [processing, setProcessing] = useState(false);

  const activeCaseId = fixedCaseId || caseId;

  const { data: cases } = useQuery({
    queryKey: ["cases-enh"],
    queryFn: () => apiRequest<any[]>("/cases"),
    enabled: !fixedCaseId,
  });

  const { data: observations } = useQuery({
    queryKey: ["obs-enh", activeCaseId],
    queryFn: () => apiRequest<any[]>(`/video-analysis/observations?case_id=${activeCaseId}`),
    enabled: Boolean(activeCaseId),
  });

  const handleApply = async () => {
    if (!activeCaseId || !obsId) return;
    setProcessing(true);
    try {
      const res = await apiRequest<any>("/enhancement/apply", {
        method: "POST",
        body: JSON.stringify({
          case_id: activeCaseId,
          source_type: "OBSERVATION",
          source_id: obsId,
          brightness,
          contrast,
          clahe_clip: claheClip,
          denoise_strength: denoise,
          sharpen_amount: sharpen,
          normalize,
        }),
      });
      setResult(res);
      qc.invalidateQueries({ queryKey: ["enh-jobs", activeCaseId] });
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="p-3 rounded bg-[#E6B35B]/10 border border-[#E6B35B]/30 flex items-center gap-2.5 text-xs text-[#E6B35B]">
        <AlertTriangle className="w-4 h-4 shrink-0" />
        <span>
          Conservative enhancement adjusts tonal and noise characteristics only. It does not invent facial details or recover unrecorded information, and may introduce artifacts.
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Controls */}
        <div className="janus-panel p-4 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2] flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#54B6D0]" /> Enhancement Parameters
          </h3>

          {!fixedCaseId && (
            <div>
              <label className="block text-xs text-[#94A2B2] mb-1">Investigation Case</label>
              <select
                value={caseId}
                onChange={(e) => {
                  setCaseId(e.target.value);
                  setObsId("");
                  setResult(null);
                }}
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
            <label className="block text-xs text-[#94A2B2] mb-1">Facial Observation</label>
            <select
              value={obsId}
              onChange={(e) => {
                setObsId(e.target.value);
                setResult(null);
              }}
              className="janus-input"
            >
              <option value="">-- Select Observation --</option>
              {observations?.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.id.slice(0, 8)} · Qual {o.quality_score} · {(o.timestamp_ms / 1000).toFixed(1)}s
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2 text-xs">
            <div>
              <div className="flex justify-between text-[#94A2B2]">
                <span>Brightness</span>
                <span className="font-mono">{brightness}</span>
              </div>
              <input type="range" min={-50} max={50} value={brightness} onChange={(e) => setBrightness(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-[#94A2B2]">
                <span>Contrast</span>
                <span className="font-mono">{contrast.toFixed(2)}</span>
              </div>
              <input type="range" min={0.6} max={1.8} step={0.05} value={contrast} onChange={(e) => setContrast(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-[#94A2B2]">
                <span>CLAHE Clip</span>
                <span className="font-mono">{claheClip.toFixed(1)}</span>
              </div>
              <input type="range" min={0} max={4} step={0.2} value={claheClip} onChange={(e) => setClaheClip(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-[#94A2B2]">
                <span>NLM Denoise</span>
                <span className="font-mono">{denoise}</span>
              </div>
              <input type="range" min={0} max={12} step={1} value={denoise} onChange={(e) => setDenoise(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-[#94A2B2]">
                <span>Conservative Sharpen</span>
                <span className="font-mono">{sharpen.toFixed(2)}</span>
              </div>
              <input type="range" min={0} max={1.2} step={0.05} value={sharpen} onChange={(e) => setSharpen(Number(e.target.value))} className="w-full" />
            </div>
            <label className="flex items-center gap-2 pt-1">
              <input type="checkbox" checked={normalize} onChange={(e) => setNormalize(e.target.checked)} />
              <span>Normalize dynamic range</span>
            </label>
          </div>

          <div className="flex gap-2 pt-2">
            <button
              onClick={() => {
                setBrightness(0);
                setContrast(1.0);
                setClaheClip(1.5);
                setDenoise(0);
                setSharpen(0.2);
                setNormalize(false);
              }}
              className="janus-btn-secondary text-xs"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Reset
            </button>
            <button
              disabled={!obsId || processing}
              onClick={handleApply}
              className="janus-btn-primary text-xs flex-1"
            >
              {processing ? "Processing..." : "Generate Enhanced Derivative"}
            </button>
          </div>
        </div>

        {/* Side-by-Side Comparison */}
        <div className="lg:col-span-2 janus-panel p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
              Original vs. Enhanced Derivative
            </h3>
            <div className="flex items-center gap-2">
              <button onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))} className="janus-btn-secondary p-1.5">
                <ZoomOut className="w-3.5 h-3.5" />
              </button>
              <span className="font-mono text-xs">{Math.round(zoom * 100)}%</span>
              <button onClick={() => setZoom((z) => Math.min(3, z + 0.25))} className="janus-btn-secondary p-1.5">
                <ZoomIn className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <div className="text-[11px] font-mono text-[#94A2B2] text-center">
                LEFT: ORIGINAL IMAGE (IMMUTABLE)
              </div>
              <div className="h-64 bg-[#080B10] border border-[#273442] rounded overflow-hidden flex items-center justify-center">
                {obsId ? (
                  <div style={{ transform: `scale(${zoom})`, transition: "transform 0.15s" }}>
                    <AuthImage
                      apiPath={`/video-analysis/observations/${obsId}/image`}
                      alt="Original"
                      className="max-h-56 object-contain"
                    />
                  </div>
                ) : (
                  <span className="text-xs text-[#94A2B2]">Select an observation</span>
                )}
              </div>
              {result && (
                <div className="text-[11px] font-mono text-[#94A2B2] p-2 rounded bg-[#0D1219] border border-[#273442]">
                  Score: {result.quality_before.suitability_score} · Blur: {result.quality_before.blur_laplacian}
                </div>
              )}
            </div>

            <div className="space-y-2">
              <div className="text-[11px] font-mono text-[#54B6D0] text-center">
                RIGHT: ENHANCED DERIVATIVE
              </div>
              <div className="h-64 bg-[#080B10] border border-[#273442] rounded overflow-hidden flex items-center justify-center">
                {result ? (
                  <div style={{ transform: `scale(${zoom})`, transition: "transform 0.15s" }}>
                    <AuthImage
                      apiPath={`/enhancement/derivatives/${result.output_derivative_id}/image`}
                      alt="Enhanced"
                      className="max-h-56 object-contain"
                    />
                  </div>
                ) : (
                  <span className="text-xs text-[#94A2B2]">Click Generate to preview</span>
                )}
              </div>
              {result && (
                <div className="text-[11px] font-mono text-[#53C99A] p-2 rounded bg-[#0D1219] border border-[#273442] flex items-center justify-between">
                  <span>
                    Score: {result.quality_after.suitability_score} · Blur: {result.quality_after.blur_laplacian}
                  </span>
                  {onSendToRecognition && (
                    <button
                      onClick={() =>
                        onSendToRecognition(activeCaseId, "DERIVATIVE", result.output_derivative_id)
                      }
                      className="text-[#54B6D0] hover:underline inline-flex items-center gap-1"
                    >
                      <ScanFace className="w-3.5 h-3.5" /> Search
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
