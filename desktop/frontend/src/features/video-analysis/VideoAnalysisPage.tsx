import React, { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, Camera, CheckCircle, XCircle, Sliders, ScanFace } from "lucide-react";
import { apiRequest, getAuthToken } from "../../services/api";
import { AuthImage } from "../../components/AuthImage";
import { StatusBadge } from "../../components/StatusBadge";

export function VideoAnalysisPage({
  fixedCaseId,
  onSendToEnhancement,
  onSendToRecognition,
}: {
  fixedCaseId?: string;
  onSendToEnhancement?: (caseId: string, obsId: string) => void;
  onSendToRecognition?: (caseId: string, obsId: string) => void;
}) {
  const qc = useQueryClient();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState(fixedCaseId || "");
  const [selectedEvId, setSelectedEvId] = useState("");
  const [mode, setMode] = useState<"INTERVAL" | "RANGE" | "SCENE">("INTERVAL");
  const [intervalSec, setIntervalSec] = useState(1.0);
  const [maxFrames, setMaxFrames] = useState(30);
  const [videoBlobUrl, setVideoBlobUrl] = useState<string | null>(null);
  const [playbackRate, setPlaybackRate] = useState(1);

  const activeCaseId = fixedCaseId || selectedCaseId;

  const { data: cases } = useQuery({
    queryKey: ["cases-for-video"],
    queryFn: () => apiRequest<any[]>("/cases"),
    enabled: !fixedCaseId,
  });

  const { data: evidenceList } = useQuery({
    queryKey: ["evidence-for-video", activeCaseId],
    queryFn: () => apiRequest<any[]>(`/evidence?case_id=${activeCaseId}`),
    enabled: Boolean(activeCaseId),
  });

  const { data: jobs } = useQuery({
    queryKey: ["video-jobs", activeCaseId],
    queryFn: () => apiRequest<any[]>(`/video-analysis/jobs?case_id=${activeCaseId}`),
    enabled: Boolean(activeCaseId),
    refetchInterval: 2000,
  });

  const { data: observations } = useQuery({
    queryKey: ["facial-observations", activeCaseId],
    queryFn: () => apiRequest<any[]>(`/video-analysis/observations?case_id=${activeCaseId}`),
    enabled: Boolean(activeCaseId),
    refetchInterval: 3000,
  });

  const selectedEv = evidenceList?.find((e) => e.id === selectedEvId);

  useEffect(() => {
    let active = true;
    let url: string | null = null;
    if (!selectedEv || selectedEv.media_type !== "VIDEO") {
      setVideoBlobUrl(null);
      return;
    }
    const token = getAuthToken();
    fetch(`http://127.0.0.1:8742/api/v1/evidence/${selectedEv.id}/file`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then((r) => r.blob())
      .then((b) => {
        if (!active) return;
        url = URL.createObjectURL(b);
        setVideoBlobUrl(url);
      });
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [selectedEv?.id]);

  const handleStartJob = async () => {
    if (!selectedEvId) return;
    await apiRequest("/video-analysis/jobs", {
      method: "POST",
      body: JSON.stringify({
        evidence_id: selectedEvId,
        mode,
        interval_seconds: intervalSec,
        max_frames: maxFrames,
      }),
    });
    qc.invalidateQueries({ queryKey: ["video-jobs", activeCaseId] });
    qc.invalidateQueries({ queryKey: ["facial-observations", activeCaseId] });
  };

  const handleManualSnapshot = async () => {
    if (!selectedEvId || !videoRef.current) return;
    const tsMs = Math.round(videoRef.current.currentTime * 1000);
    await apiRequest("/video-analysis/manual-snapshot", {
      method: "POST",
      body: JSON.stringify({ evidence_id: selectedEvId, timestamp_ms: tsMs }),
    });
    qc.invalidateQueries({ queryKey: ["facial-observations", activeCaseId] });
  };

  const updateObsStatus = async (obsId: string, review_status: string) => {
    await apiRequest(`/video-analysis/observations/${obsId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ review_status }),
    });
    qc.invalidateQueries({ queryKey: ["facial-observations", activeCaseId] });
  };

  return (
    <div className="space-y-4">
      <div className="janus-panel p-4 grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        {!fixedCaseId && (
          <div>
            <label className="block text-xs text-[#94A2B2] mb-1">Investigation Case</label>
            <select
              value={selectedCaseId}
              onChange={(e) => {
                setSelectedCaseId(e.target.value);
                setSelectedEvId("");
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
          <label className="block text-xs text-[#94A2B2] mb-1">Evidence Item</label>
          <select
            value={selectedEvId}
            onChange={(e) => setSelectedEvId(e.target.value)}
            className="janus-input"
          >
            <option value="">-- Select Video / Image --</option>
            {evidenceList?.map((ev) => (
              <option key={ev.id} value={ev.id}>
                {ev.evidence_ref} ({ev.media_type})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-[#94A2B2] mb-1">Sampling Mode & Interval (s)</label>
          <div className="flex gap-2">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as any)}
              className="janus-input"
            >
              <option value="INTERVAL">Interval</option>
              <option value="SCENE">Scene Change</option>
              <option value="RANGE">Range</option>
            </select>
            <input
              type="number"
              step={0.5}
              min={0.5}
              value={intervalSec}
              onChange={(e) => setIntervalSec(Number(e.target.value))}
              className="janus-input w-20 font-mono"
            />
          </div>
        </div>
        <button
          disabled={!selectedEvId}
          onClick={handleStartJob}
          className="janus-btn-primary text-xs"
        >
          <Play className="w-3.5 h-3.5" />
          Extract Frames & Detect Faces
        </button>
      </div>

      {/* Video Player */}
      {selectedEv?.media_type === "VIDEO" && (
        <div className="janus-panel p-4 space-y-3">
          <div className="flex items-center justify-between text-xs text-[#94A2B2]">
            <span className="font-mono">
              {selectedEv.evidence_ref} · {selectedEv.width}x{selectedEv.height} ·{" "}
              {selectedEv.fps || "?"} fps
            </span>
            <div className="flex items-center gap-2">
              {[0.5, 1, 2].map((r) => (
                <button
                  key={r}
                  onClick={() => {
                    setPlaybackRate(r);
                    if (videoRef.current) videoRef.current.playbackRate = r;
                  }}
                  className={`px-2 py-0.5 rounded font-mono text-[11px] border ${
                    playbackRate === r
                      ? "bg-[#54B6D0] text-[#080B10] border-[#54B6D0]"
                      : "border-[#273442] text-[#94A2B2]"
                  }`}
                >
                  {r}x
                </button>
              ))}
              <button onClick={handleManualSnapshot} className="janus-btn-secondary py-1 px-2.5 text-xs">
                <Camera className="w-3.5 h-3.5" /> Capture Frame
              </button>
            </div>
          </div>
          {videoBlobUrl ? (
            <video
              ref={videoRef}
              src={videoBlobUrl}
              controls
              className="w-full max-h-[360px] bg-black rounded border border-[#273442]"
            />
          ) : (
            <div className="h-48 bg-[#0D1219] rounded flex items-center justify-center text-xs font-mono text-[#94A2B2]">
              LOADING VIDEO STREAM...
            </div>
          )}
        </div>
      )}

      {/* Jobs Progress */}
      {jobs && jobs.length > 0 && (
        <div className="janus-panel p-3 flex flex-wrap gap-3">
          {jobs.slice(0, 4).map((j) => (
            <div
              key={j.id}
              className="px-3 py-2 rounded bg-[#0D1219] border border-[#273442] text-xs flex items-center gap-3"
            >
              <StatusBadge value={j.status} />
              <span className="font-mono">
                {j.frames_extracted} frames · {j.faces_detected} faces ({j.progress_percent}%)
              </span>
            </div>
          ))}
        </div>
      )}

      {/* Facial Observation Gallery */}
      <div className="janus-panel p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
            Extracted Facial Observations ({observations?.length || 0})
          </h3>
          <span className="text-[11px] text-[#94A2B2]">
            Select relevant observations manually before recognition search.
          </span>
        </div>
        {!observations?.length ? (
          <div className="py-8 text-center text-xs text-[#94A2B2]">
            No facial observations extracted for this case yet.
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {observations.map((o) => (
              <div
                key={o.id}
                className="janus-elevated p-2.5 space-y-2 flex flex-col justify-between"
              >
                <AuthImage
                  apiPath={`/video-analysis/observations/${o.id}/image`}
                  alt={o.id}
                  className="w-full aspect-square object-cover rounded border border-[#273442]"
                />
                <div className="text-[10px] font-mono space-y-0.5 text-[#94A2B2]">
                  <div className="flex justify-between">
                    <span>{o.track_label || "NO TRACK"}</span>
                    <span>{(o.timestamp_ms / 1000).toFixed(1)}s</span>
                  </div>
                  <div className="flex justify-between">
                    <span>Qual: {o.quality_score}</span>
                    <span>Conf: {o.detection_confidence ?? "-"}</span>
                  </div>
                </div>
                <StatusBadge value={o.review_status} />
                <div className="flex items-center justify-between pt-1 border-t border-[#273442]">
                  <button
                    onClick={() => updateObsStatus(o.id, "SELECTED")}
                    title="Select"
                    className="text-[#53C99A] hover:opacity-80"
                  >
                    <CheckCircle className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => updateObsStatus(o.id, "REJECTED")}
                    title="Reject"
                    className="text-[#D96D76] hover:opacity-80"
                  >
                    <XCircle className="w-4 h-4" />
                  </button>
                  {onSendToEnhancement && (
                    <button
                      onClick={() => onSendToEnhancement(o.case_id, o.id)}
                      title="Enhance Image"
                      className="text-[#E6B35B] hover:opacity-80"
                    >
                      <Sliders className="w-4 h-4" />
                    </button>
                  )}
                  {onSendToRecognition && (
                    <button
                      onClick={() => onSendToRecognition(o.case_id, o.id)}
                      title="Run Facial Recognition"
                      className="text-[#54B6D0] hover:opacity-80"
                    >
                      <ScanFace className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
