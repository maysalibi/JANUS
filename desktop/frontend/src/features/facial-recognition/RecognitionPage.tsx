import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ScanFace, AlertTriangle, CheckCircle2, Scale } from "lucide-react";
import { apiRequest } from "../../services/api";
import { AuthImage } from "../../components/AuthImage";
import { StatusBadge } from "../../components/StatusBadge";

export function RecognitionPage({
  fixedCaseId,
  initialSource,
}: {
  fixedCaseId?: string;
  initialSource?: { sourceType: "OBSERVATION" | "DERIVATIVE"; sourceId: string } | null;
}) {
  const qc = useQueryClient();
  const [caseId, setCaseId] = useState(fixedCaseId || "");
  const [sourceType, setSourceType] = useState<"OBSERVATION" | "DERIVATIVE">(
    initialSource?.sourceType || "OBSERVATION"
  );
  const [sourceId, setSourceId] = useState(initialSource?.sourceId || "");
  const [threshold, setThreshold] = useState(0.42);
  const [activeSearch, setActiveSearch] = useState<any | null>(null);
  const [compareCandidate, setCompareCandidate] = useState<any | null>(null);
  const [decision, setDecision] = useState("RETAINED");
  const [reviewObs, setReviewObs] = useState("");
  const [qualityLim, setQualityLim] = useState("");
  const [reviewSaved, setReviewSaved] = useState(false);
  const [searching, setSearching] = useState(false);

  const activeCaseId = fixedCaseId || caseId;

  const { data: cases } = useQuery({
    queryKey: ["cases-rec"],
    queryFn: () => apiRequest<any[]>("/cases"),
    enabled: !fixedCaseId,
  });

  const { data: observations } = useQuery({
    queryKey: ["obs-rec", activeCaseId],
    queryFn: () => apiRequest<any[]>(`/video-analysis/observations?case_id=${activeCaseId}`),
    enabled: Boolean(activeCaseId),
  });

  const { data: history } = useQuery({
    queryKey: ["rec-history", activeCaseId],
    queryFn: () => apiRequest<any[]>(`/recognition/searches?case_id=${activeCaseId}`),
    enabled: Boolean(activeCaseId),
  });

  const handleRunSearch = async () => {
    if (!activeCaseId || !sourceId) return;
    setSearching(true);
    setReviewSaved(false);
    try {
      const res = await apiRequest<any>("/recognition/search", {
        method: "POST",
        body: JSON.stringify({
          case_id: activeCaseId,
          source_type: sourceType,
          source_id: sourceId,
          threshold,
          top_k: 10,
        }),
      });
      setActiveSearch(res);
      setCompareCandidate(res.candidates?.[0] || null);
      qc.invalidateQueries({ queryKey: ["rec-history", activeCaseId] });
    } finally {
      setSearching(false);
    }
  };

  const handleLoadSearch = async (searchId: string) => {
    const res = await apiRequest<any>(`/recognition/searches/${searchId}`);
    setActiveSearch(res);
    setCompareCandidate(res.candidates?.[0] || null);
    setReviewSaved(false);
  };

  const handleSubmitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSearch) return;
    await apiRequest(`/recognition/searches/${activeSearch.id}/review`, {
      method: "POST",
      body: JSON.stringify({
        selected_candidate_id: compareCandidate?.id || null,
        decision,
        observations: reviewObs,
        image_quality_limitations: qualityLim || null,
      }),
    });
    setReviewSaved(true);
    setReviewObs("");
    qc.invalidateQueries({ queryKey: ["rec-history", activeCaseId] });
  };

  const probeImgPath =
    activeSearch?.source_type === "DERIVATIVE"
      ? `/enhancement/derivatives/${activeSearch.source_id}/image`
      : activeSearch?.source_id
      ? `/video-analysis/observations/${activeSearch.source_id}/image`
      : sourceId
      ? sourceType === "DERIVATIVE"
        ? `/enhancement/derivatives/${sourceId}/image`
        : `/video-analysis/observations/${sourceId}/image`
      : null;

  return (
    <div className="space-y-4">
      {/* Search Configuration */}
      <div className="janus-panel p-4 grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        {!fixedCaseId && (
          <div>
            <label className="block text-xs text-[#94A2B2] mb-1">Investigation Case</label>
            <select
              value={caseId}
              onChange={(e) => {
                setCaseId(e.target.value);
                setSourceId("");
                setActiveSearch(null);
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
          <label className="block text-xs text-[#94A2B2] mb-1">Source Observation / Derivative</label>
          <select
            value={sourceId}
            onChange={(e) => {
              setSourceType("OBSERVATION");
              setSourceId(e.target.value);
            }}
            className="janus-input"
          >
            <option value="">-- Select Facial Observation --</option>
            {observations?.map((o) => (
              <option key={o.id} value={o.id}>
                {o.id.slice(0, 8)} · Qual {o.quality_score}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs text-[#94A2B2] mb-1">
            Similarity Threshold ({threshold.toFixed(2)})
          </label>
          <input
            type="range"
            min={0.1}
            max={0.95}
            step={0.02}
            value={threshold}
            onChange={(e) => setThreshold(Number(e.target.value))}
            className="w-full"
          />
        </div>
        <button
          disabled={!activeCaseId || !sourceId || searching}
          onClick={handleRunSearch}
          className="janus-btn-primary text-xs"
        >
          <ScanFace className="w-4 h-4" />
          {searching ? "Searching Index..." : "Execute Biometric Search"}
        </button>
      </div>

      {/* Results Area */}
      {activeSearch && (
        <div className="space-y-4">
          <div className="janus-panel p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-3">
                <span className="font-mono text-sm text-[#54B6D0]">{activeSearch.search_ref}</span>
                <StatusBadge value={activeSearch.outcome} />
              </div>
              <div className="text-xs font-mono text-[#94A2B2]">
                Model: {activeSearch.model_name} ({activeSearch.model_version}) · Threshold:{" "}
                {activeSearch.threshold_used}
              </div>
            </div>

            {activeSearch.quality_warning && (
              <div className="p-2.5 rounded bg-[#E6B35B]/10 border border-[#E6B35B]/40 text-xs text-[#E6B35B] flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{activeSearch.quality_warning}</span>
              </div>
            )}

            <div className="text-[11px] text-[#94A2B2] italic">
              Similarity scores represent mathematical vector distance in embedding space, NOT identity probability. A candidate is never an automated identification.
            </div>
          </div>

          {!activeSearch.candidates?.length ? (
            <div className="janus-panel p-8 text-center space-y-1">
              <div className="text-sm font-mono font-semibold text-[#E8EDF3]">
                NO SUPPORTED MATCH FOUND
              </div>
              <div className="text-xs text-[#94A2B2]">
                No registered-person embedding met the configured similarity threshold ({activeSearch.threshold_used}). This does not establish absence from the database.
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
              {activeSearch.candidates.map((c: any) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setCompareCandidate(c)}
                  className={`janus-elevated p-3 text-left space-y-2 transition-colors ${
                    compareCandidate?.id === c.id ? "border-[#54B6D0]" : ""
                  }`}
                >
                  <div className="flex justify-between items-center text-[10px] font-mono text-[#94A2B2]">
                    <span>RANK #{c.rank}</span>
                    <span className="text-[#54B6D0] font-semibold">
                      {(c.similarity_score * 100).toFixed(1)}% sim
                    </span>
                  </div>
                  <AuthImage
                    apiPath={`/persons/${c.person_id}/photo`}
                    alt={c.person_internal_ref}
                    className="w-full aspect-square object-cover rounded border border-[#273442]"
                  />
                  <div className="text-xs font-medium truncate">
                    {c.first_name} {c.family_name}
                  </div>
                  <div className="text-[10px] font-mono text-[#94A2B2]">
                    {c.person_internal_ref} · {c.national_id_masked}
                  </div>
                </button>
              ))}
            </div>
          )}

          {/* Side-by-Side Comparison + Expert Review */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="janus-panel p-4 space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2] flex items-center gap-2">
                <Scale className="w-4 h-4 text-[#54B6D0]" /> Candidate Comparison Workspace
              </h3>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1 text-center">
                  <div className="text-[10px] font-mono text-[#94A2B2]">SELECTED EVIDENCE</div>
                  {probeImgPath && (
                    <AuthImage
                      apiPath={probeImgPath}
                      alt="Probe"
                      className="w-full aspect-square object-contain bg-[#080B10] rounded border border-[#273442]"
                    />
                  )}
                </div>
                <div className="space-y-1 text-center">
                  <div className="text-[10px] font-mono text-[#54B6D0]">
                    {compareCandidate ? `CANDIDATE #${compareCandidate.rank}` : "NO CANDIDATE SELECTED"}
                  </div>
                  {compareCandidate ? (
                    <AuthImage
                      apiPath={`/persons/${compareCandidate.person_id}/photo`}
                      alt={compareCandidate.person_internal_ref}
                      className="w-full aspect-square object-contain bg-[#080B10] rounded border border-[#273442]"
                    />
                  ) : (
                    <div className="w-full aspect-square bg-[#080B10] rounded border border-[#273442] flex items-center justify-center text-xs text-[#94A2B2]">
                      N/A
                    </div>
                  )}
                </div>
              </div>
            </div>

            <form onSubmit={handleSubmitReview} className="janus-panel p-4 space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
                Expert Review & Decision (Immutable Audit)
              </h3>
              {reviewSaved && (
                <div className="p-2 rounded bg-[#53C99A]/15 border border-[#53C99A]/40 text-xs text-[#53C99A] flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4" /> Expert review recorded in audit history.
                </div>
              )}
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Review Decision</label>
                <select
                  value={decision}
                  onChange={(e) => setDecision(e.target.value)}
                  className="janus-input"
                >
                  <option value="RETAINED">Candidate retained for further examination</option>
                  <option value="EXPERT_CONFIRMED_ASSOCIATION">
                    Association independently confirmed by authorized expert
                  </option>
                  <option value="NO_SUPPORTED_MATCH">No supported match</option>
                  <option value="INCONCLUSIVE">Inconclusive</option>
                  <option value="ADDITIONAL_EVIDENCE_REQUIRED">Additional evidence required</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Analytical Observations *</label>
                <textarea
                  required
                  rows={3}
                  value={reviewObs}
                  onChange={(e) => setReviewObs(e.target.value)}
                  placeholder="Document morphological observations, comparison basis, and reasoning..."
                  className="janus-input"
                />
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Image Quality Limitations</label>
                <input
                  value={qualityLim}
                  onChange={(e) => setQualityLim(e.target.value)}
                  placeholder="e.g., Motion blur, low resolution, off-angle pose"
                  className="janus-input"
                />
              </div>
              <button type="submit" className="janus-btn-primary text-xs">
                Record Expert Decision
              </button>
            </form>
          </div>
        </div>
      )}

      {/* Search History */}
      {history && history.length > 0 && (
        <div className="janus-panel overflow-hidden">
          <div className="px-4 py-2.5 border-b border-[#273442] text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
            Case Recognition Search History
          </div>
          <div className="divide-y divide-[#273442]">
            {history.map((h) => (
              <div key={h.id} className="px-4 py-2.5 flex items-center justify-between text-xs">
                <div className="flex items-center gap-3">
                  <span className="font-mono text-[#54B6D0]">{h.search_ref}</span>
                  <StatusBadge value={h.outcome} />
                  <span className="text-[#94A2B2] font-mono">
                    {new Date(h.created_at).toLocaleString()}
                  </span>
                </div>
                <button
                  onClick={() => handleLoadSearch(h.id)}
                  className="text-[#54B6D0] hover:underline"
                >
                  Open Results
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
