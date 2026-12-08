import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import { apiRequest } from "../../services/api";
import { useAuth } from "../../store/authContext";
import { StatusBadge } from "../../components/StatusBadge";

const CHART_COLORS = ["#54B6D0", "#E6B35B", "#53C99A", "#D96D76", "#8CAFC4", "#94A2B2"];

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return `${h}h ${m}m`;
}

export function DashboardPage({ onOpenCase }: { onOpenCase: (caseId: string) => void }) {
  const { user } = useAuth();
  const isAdmin = user?.role === "ADMIN";
  const [days, setDays] = useState(30);

  const { data, isLoading } = useQuery({
    queryKey: ["dashboard", isAdmin ? "admin" : "expert", days],
    queryFn: () =>
      apiRequest<any>(isAdmin ? `/dashboards/admin?days=${days}` : `/dashboards/expert?days=${days}`),
  });

  if (isLoading || !data) {
    return (
      <div className="janus-panel p-8 text-xs font-mono text-[#94A2B2]">
        LOADING ANALYTICAL METRICS...
      </div>
    );
  }

  const kpis = data.kpis;
  const kpiCards = isAdmin
    ? [
        { label: "Registered Persons", value: kpis.total_registered_persons },
        { label: "Total Cases", value: kpis.total_investigation_cases },
        { label: "Open Cases", value: kpis.open_cases },
        { label: "In Progress", value: kpis.in_progress_cases },
        { label: "Closed Cases", value: kpis.closed_cases },
        { label: "Confirmed Associations", value: kpis.confirmed_associations },
        { label: "No Supported Match", value: kpis.no_supported_match },
        { label: "Biometric Searches", value: kpis.total_biometric_searches },
        { label: "Active Experts", value: `${kpis.active_experts} / ${kpis.total_experts}` },
        { label: "Evidence Files", value: kpis.total_evidence_files },
        { label: "Imported Images", value: kpis.total_imported_images },
        { label: "Pending / Failed Jobs", value: `${kpis.pending_biometric_jobs} / ${kpis.failed_processing_jobs}` },
      ]
    : [
        { label: "Assigned Cases", value: kpis.total_assigned_cases },
        { label: "Open Cases", value: kpis.open_cases },
        { label: "In Progress", value: kpis.in_progress_cases },
        { label: "Closed Cases", value: kpis.closed_cases },
        { label: "Candidate Associations", value: kpis.cases_with_associations },
        { label: "No Supported Match", value: kpis.cases_no_supported_match },
        { label: "Recognition Searches", value: kpis.total_recognition_searches },
        { label: "Requiring Review", value: kpis.cases_requiring_review },
        { label: "Recorded Session Time", value: formatDuration(kpis.total_recorded_session_seconds) },
      ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="text-xs text-[#94A2B2]">
          Real-time metrics computed from authenticated database records.
        </div>
        <div className="flex items-center gap-1 bg-[#111923] border border-[#273442] rounded p-1">
          {[7, 30, 90].map((d) => (
            <button
              key={d}
              onClick={() => setDays(d)}
              className={`px-2.5 py-1 rounded text-xs font-mono ${
                days === d
                  ? "bg-[#54B6D0] text-[#080B10] font-semibold"
                  : "text-[#94A2B2] hover:text-[#E8EDF3]"
              }`}
            >
              {d}D
            </button>
          ))}
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-3">
        {kpiCards.map((c) => (
          <div key={c.label} className="janus-panel p-4">
            <div className="text-[11px] text-[#94A2B2] truncate">{c.label}</div>
            <div className="text-xl font-mono font-semibold text-[#E8EDF3] mt-1">{c.value}</div>
          </div>
        ))}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="janus-panel p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2] mb-3">
            Case Status Distribution
          </h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.charts.case_status_distribution}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={48}
                  outerRadius={80}
                  paddingAngle={2}
                >
                  {data.charts.case_status_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: "#111923", borderColor: "#273442", fontSize: 12 }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="janus-panel p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2] mb-3">
            Recognition Outcome Distribution (Separate Metric)
          </h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={
                    data.charts.recognition_outcome_distribution.length > 0
                      ? data.charts.recognition_outcome_distribution
                      : [{ name: "NONE", value: 1 }]
                  }
                  dataKey="value"
                  nameKey="name"
                  innerRadius={48}
                  outerRadius={80}
                  paddingAngle={2}
                >
                  {data.charts.recognition_outcome_distribution.map((_: any, i: number) => (
                    <Cell key={i} fill={CHART_COLORS[(i + 2) % CHART_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: "#111923", borderColor: "#273442", fontSize: 12 }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="janus-panel p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2] mb-3">
            Weekly Cases Created
          </h3>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.charts.weekly_cases_created}>
                <CartesianGrid stroke="#273442" strokeDasharray="3 3" />
                <XAxis dataKey="week" stroke="#94A2B2" fontSize={11} />
                <YAxis stroke="#94A2B2" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#111923", borderColor: "#273442", fontSize: 12 }}
                />
                <Line type="monotone" dataKey="count" stroke="#54B6D0" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="janus-panel p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A2B2] mb-3">
            Weekly Biometric Searches Completed
          </h3>
          <div className="h-52">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.charts.weekly_searches_completed}>
                <CartesianGrid stroke="#273442" strokeDasharray="3 3" />
                <XAxis dataKey="week" stroke="#94A2B2" fontSize={11} />
                <YAxis stroke="#94A2B2" fontSize={11} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#111923", borderColor: "#273442", fontSize: 12 }}
                />
                <Line type="monotone" dataKey="count" stroke="#53C99A" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Cases Table */}
      <div className="janus-panel overflow-hidden">
        <div className="px-4 py-3 border-b border-[#273442] text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
          Recent Investigation Cases
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
              <tr>
                <th className="px-4 py-2.5 font-mono">Case #</th>
                <th className="px-4 py-2.5">Title</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Search Outcome</th>
                <th className="px-4 py-2.5">Updated</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#273442]">
              {data.recent_cases.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-[#94A2B2]">
                    No investigation cases recorded yet.
                  </td>
                </tr>
              ) : (
                data.recent_cases.map((c: any) => (
                  <tr key={c.id} className="hover:bg-[#17222E]/60">
                    <td className="px-4 py-2.5 font-mono text-[#54B6D0]">{c.case_number}</td>
                    <td className="px-4 py-2.5 font-medium">{c.title}</td>
                    <td className="px-4 py-2.5"><StatusBadge value={c.status} /></td>
                    <td className="px-4 py-2.5"><StatusBadge value={c.search_outcome_summary} /></td>
                    <td className="px-4 py-2.5 font-mono text-[#94A2B2]">
                      {new Date(c.updated_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        onClick={() => onOpenCase(c.id)}
                        className="text-xs text-[#54B6D0] hover:underline font-medium"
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
      </div>
    </div>
  );
}
