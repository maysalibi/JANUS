import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, ArrowLeft, Clock, Send } from "lucide-react";
import { apiRequest } from "../../services/api";
import { StatusBadge } from "../../components/StatusBadge";
import { EvidencePage } from "../evidence/EvidencePage";
import { VideoAnalysisPage } from "../video-analysis/VideoAnalysisPage";
import { EnhancementPage } from "../image-enhancement/EnhancementPage";
import { RecognitionPage } from "../facial-recognition/RecognitionPage";
import { ReportsPage } from "../reports/ReportsPage";

type CaseTab =
  | "overview"
  | "evidence"
  | "video"
  | "frames"
  | "enhancement"
  | "recognition"
  | "reviews"
  | "observations"
  | "sessions"
  | "reports"
  | "history";

export function CasesPage({
  selectedCaseId,
  onSelectCase,
}: {
  selectedCaseId: string | null;
  onSelectCase: (id: string | null) => void;
}) {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("Surveillance Review");
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");
  const [activeTab, setActiveTab] = useState<CaseTab>("overview");
  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [enhObsId, setEnhObsId] = useState<string | undefined>(undefined);
  const [recSource, setRecSource] = useState<{
    sourceType: "OBSERVATION" | "DERIVATIVE";
    sourceId: string;
  } | null>(null);

  const { data: cases } = useQuery({
    queryKey: ["cases"],
    queryFn: () => apiRequest<any[]>("/cases"),
  });

  const { data: detail, refetch: refetchDetail } = useQuery({
    queryKey: ["case-detail", selectedCaseId],
    queryFn: () => apiRequest<any>(`/cases/${selectedCaseId}`),
    enabled: Boolean(selectedCaseId),
  });

  // Work-Session Lifecycle when opening a case
  useEffect(() => {
    if (!selectedCaseId) return;
    let sessionId: string | null = null;
    let timer: number | null = null;

    apiRequest<{ session_id: string }>(`/cases/${selectedCaseId}/sessions/start`, {
      method: "POST",
    })
      .then((res) => {
        sessionId = res.session_id;
        timer = window.setInterval(() => {
          if (sessionId) {
            apiRequest(`/cases/${selectedCaseId}/sessions/${sessionId}/heartbeat`, {
              method: "POST",
            }).catch(() => {});
          }
        }, 30000);
      })
      .catch(() => {});

    return () => {
      if (timer) window.clearInterval(timer);
      if (sessionId) {
        apiRequest(`/cases/${selectedCaseId}/sessions/${sessionId}/end`, {
          method: "POST",
        }).catch(() => {});
      }
    };
  }, [selectedCaseId]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiRequest<any>("/cases", {
      method: "POST",
      body: JSON.stringify({
        title,
        category,
        incident_location: location || null,
        description: description || null,
      }),
    });
    setShowCreate(false);
    setTitle("");
    setLocation("");
    setDescription("");
    qc.invalidateQueries({ queryKey: ["cases"] });
    onSelectCase(res.id);
  };

  const handleStatusChange = async (newStatus: string) => {
    if (!selectedCaseId) return;
    await apiRequest(`/cases/${selectedCaseId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus }),
    });
    refetchDetail();
    qc.invalidateQueries({ queryKey: ["cases"] });
  };

  const handleAddObservation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedCaseId) return;
    await apiRequest(`/cases/${selectedCaseId}/observations`, {
      method: "POST",
      body: JSON.stringify({ title: noteTitle, content: noteContent }),
    });
    setNoteTitle("");
    setNoteContent("");
    refetchDetail();
  };

  if (selectedCaseId && detail) {
    const tabs: { id: CaseTab; label: string }[] = [
      { id: "overview", label: "Overview" },
      { id: "evidence", label: "Evidence" },
      { id: "video", label: "Video Analysis" },
      { id: "frames", label: "Extracted Frames" },
      { id: "enhancement", label: "Image Enhancement" },
      { id: "recognition", label: "Recognition Searches" },
      { id: "reviews", label: "Candidate Reviews" },
      { id: "observations", label: "Observations" },
      { id: "sessions", label: "Work Sessions" },
      { id: "reports", label: "Reports" },
      { id: "history", label: "History" },
    ];

    return (
      <div className="space-y-4">
        <div className="janus-panel p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              onClick={() => onSelectCase(null)}
              className="janus-btn-secondary py-1.5 px-2.5 text-xs"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Cases
            </button>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-semibold text-[#54B6D0]">
                  {detail.case_number}
                </span>
                <StatusBadge value={detail.status} />
                <StatusBadge value={detail.search_outcome_summary} />
              </div>
              <h2 className="text-base font-semibold mt-0.5">{detail.title}</h2>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-[11px] font-mono text-[#53C99A] flex items-center gap-1 mr-2">
              <Clock className="w-3.5 h-3.5" /> Session Active
            </span>
            <select
              value={detail.status}
              onChange={(e) => handleStatusChange(e.target.value)}
              className="janus-input w-36 text-xs py-1.5"
            >
              <option value="OPEN">OPEN</option>
              <option value="IN_PROGRESS">IN_PROGRESS</option>
              <option value="CLOSED">CLOSED</option>
            </select>
          </div>
        </div>

        {/* 11-Tab Navigation */}
        <div className="flex flex-wrap gap-1 border-b border-[#273442] pb-2">
          {tabs.map((tb) => (
            <button
              key={tb.id}
              onClick={() => setActiveTab(tb.id)}
              className={`px-3 py-1.5 rounded text-xs font-medium transition-colors ${
                activeTab === tb.id
                  ? "bg-[#17222E] text-[#54B6D0] border border-[#273442]"
                  : "text-[#94A2B2] hover:text-[#E8EDF3]"
              }`}
            >
              {tb.label}
            </button>
          ))}
        </div>

        {activeTab === "overview" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 janus-panel p-5 space-y-4">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
                Case Summary
              </h3>
              <p className="text-xs text-[#E8EDF3] whitespace-pre-wrap">
                {detail.description || "No incident description recorded."}
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
                <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
                  <div className="text-[11px] text-[#94A2B2]">Evidence Items</div>
                  <div className="text-lg font-mono font-semibold">{detail.counts.evidence}</div>
                </div>
                <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
                  <div className="text-[11px] text-[#94A2B2]">Analyzed Videos</div>
                  <div className="text-lg font-mono font-semibold">{detail.counts.analyzed_videos}</div>
                </div>
                <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
                  <div className="text-[11px] text-[#94A2B2]">Face Observations</div>
                  <div className="text-lg font-mono font-semibold">{detail.counts.facial_observations}</div>
                </div>
                <div className="p-3 rounded bg-[#0D1219] border border-[#273442]">
                  <div className="text-[11px] text-[#94A2B2]">Biometric Searches</div>
                  <div className="text-lg font-mono font-semibold">{detail.counts.recognition_searches}</div>
                </div>
              </div>
            </div>

            <div className="janus-panel p-5 space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
                Assigned Experts
              </h3>
              <div className="space-y-2 text-xs">
                {detail.assigned_experts.map((ex: any) => (
                  <div key={ex.id} className="p-2 rounded bg-[#0D1219] border border-[#273442]">
                    <div className="font-medium">{ex.full_name}</div>
                    <div className="font-mono text-[10px] text-[#94A2B2]">{ex.username}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {activeTab === "evidence" && <EvidencePage fixedCaseId={detail.id} />}
        {(activeTab === "video" || activeTab === "frames") && (
          <VideoAnalysisPage
            fixedCaseId={detail.id}
            onSendToEnhancement={(_cid, oid) => {
              setEnhObsId(oid);
              setActiveTab("enhancement");
            }}
            onSendToRecognition={(_cid, oid) => {
              setRecSource({ sourceType: "OBSERVATION", sourceId: oid });
              setActiveTab("recognition");
            }}
          />
        )}
        {activeTab === "enhancement" && (
          <EnhancementPage
            fixedCaseId={detail.id}
            initialObsId={enhObsId}
            onSendToRecognition={(_cid, st, sid) => {
              setRecSource({ sourceType: st, sourceId: sid });
              setActiveTab("recognition");
            }}
          />
        )}
        {(activeTab === "recognition" || activeTab === "reviews") && (
          <RecognitionPage fixedCaseId={detail.id} initialSource={recSource} />
        )}
        {activeTab === "observations" && (
          <div className="space-y-4">
            <form onSubmit={handleAddObservation} className="janus-panel p-4 space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
                Record Investigative Observation
              </h3>
              <input
                required
                value={noteTitle}
                onChange={(e) => setNoteTitle(e.target.value)}
                placeholder="Observation title"
                className="janus-input"
              />
              <textarea
                required
                rows={3}
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                placeholder="Detailed investigative note..."
                className="janus-input"
              />
              <button type="submit" className="janus-btn-primary text-xs">
                <Send className="w-3.5 h-3.5" /> Add Observation
              </button>
            </form>
            <div className="space-y-2">
              {detail.observations.map((o: any) => (
                <div key={o.id} className="janus-panel p-4">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold">{o.title}</span>
                    <span className="font-mono text-[#94A2B2]">
                      {o.author_name} · {new Date(o.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-xs text-[#94A2B2] mt-1.5 whitespace-pre-wrap">{o.content}</p>
                </div>
              ))}
            </div>
          </div>
        )}
        {activeTab === "sessions" && (
          <div className="janus-panel overflow-hidden">
            <div className="px-4 py-2.5 border-b border-[#273442] text-xs text-[#94A2B2]">
              Recorded authenticated application session time (does not establish continuous attention).
            </div>
            <table className="w-full text-xs text-left">
              <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
                <tr>
                  <th className="px-4 py-2">Expert</th>
                  <th className="px-4 py-2 font-mono">Started</th>
                  <th className="px-4 py-2 font-mono">Ended</th>
                  <th className="px-4 py-2 font-mono">Duration (s)</th>
                  <th className="px-4 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#273442]">
                {detail.work_sessions.map((s: any) => (
                  <tr key={s.id}>
                    <td className="px-4 py-2">{s.expert_name}</td>
                    <td className="px-4 py-2 font-mono">{new Date(s.started_at).toLocaleString()}</td>
                    <td className="px-4 py-2 font-mono">
                      {s.ended_at ? new Date(s.ended_at).toLocaleString() : "Active"}
                    </td>
                    <td className="px-4 py-2 font-mono">{s.duration_seconds}s</td>
                    <td className="px-4 py-2"><StatusBadge value={s.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {activeTab === "reports" && <ReportsPage fixedCaseId={detail.id} />}
        {activeTab === "history" && (
          <div className="janus-panel divide-y divide-[#273442]">
            {detail.timeline.map((ev: any) => (
              <div key={ev.id} className="px-4 py-3 flex items-center justify-between text-xs">
                <div>
                  <span className="font-mono text-[#54B6D0] mr-2">{ev.event_type}</span>
                  <span>{ev.summary}</span>
                </div>
                <span className="font-mono text-[#94A2B2]">
                  {ev.user_name} · {new Date(ev.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div className="text-xs text-[#94A2B2]">
          Annual case numbers (YYYY-NNN) are generated transactionally by the backend.
        </div>
        <button onClick={() => setShowCreate(true)} className="janus-btn-primary text-xs">
          <Plus className="w-4 h-4" /> Create Investigation Case
        </button>
      </div>

      <div className="janus-panel overflow-hidden">
        <table className="w-full text-xs text-left">
          <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
            <tr>
              <th className="px-4 py-2.5 font-mono">Case Number</th>
              <th className="px-4 py-2.5">Title</th>
              <th className="px-4 py-2.5">Category</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Search Outcome</th>
              <th className="px-4 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#273442]">
            {!cases?.length ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-[#94A2B2]">
                  No investigation cases found.
                </td>
              </tr>
            ) : (
              cases.map((c) => (
                <tr key={c.id} className="hover:bg-[#17222E]/60">
                  <td className="px-4 py-2.5 font-mono text-[#54B6D0]">{c.case_number}</td>
                  <td className="px-4 py-2.5 font-medium">{c.title}</td>
                  <td className="px-4 py-2.5 text-[#94A2B2]">{c.category}</td>
                  <td className="px-4 py-2.5"><StatusBadge value={c.status} /></td>
                  <td className="px-4 py-2.5"><StatusBadge value={c.search_outcome_summary} /></td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      onClick={() => onSelectCase(c.id)}
                      className="text-[#54B6D0] hover:underline font-medium"
                    >
                      Open Workspace
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-40 bg-black/75 flex items-center justify-center p-4">
          <div className="janus-panel max-w-md w-full p-6 space-y-4">
            <h2 className="text-base font-semibold">New Investigation Case</h2>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Case Title *</label>
                <input
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="janus-input"
                />
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Category</label>
                <input
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="janus-input"
                />
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Incident Location</label>
                <input
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  className="janus-input"
                />
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Description</label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="janus-input"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="janus-btn-secondary"
                >
                  Cancel
                </button>
                <button type="submit" className="janus-btn-primary">
                  Create Case
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
