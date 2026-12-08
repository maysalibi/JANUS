import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { HardDriveDownload, Save } from "lucide-react";
import { apiRequest } from "../../services/api";
import { StatusBadge } from "../../components/StatusBadge";

export function AuditPage() {
  const [actionFilter, setActionFilter] = useState("");
  const { data } = useQuery({
    queryKey: ["audit-logs", actionFilter],
    queryFn: () =>
      apiRequest<any>(
        `/admin/audit-logs${actionFilter ? `?action=${encodeURIComponent(actionFilter)}` : ""}`
      ),
  });

  return (
    <div className="space-y-4">
      <div className="janus-panel p-3 flex items-center justify-between gap-3">
        <input
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by action (e.g. LOGIN, REVEAL, RECOGNITION)..."
          className="janus-input max-w-sm font-mono"
        />
        <span className="text-xs font-mono text-[#94A2B2]">
          Total Events: {data?.total ?? 0}
        </span>
      </div>

      <div className="janus-panel overflow-hidden">
        <table className="w-full text-xs text-left">
          <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
            <tr>
              <th className="px-4 py-2.5 font-mono">Timestamp</th>
              <th className="px-4 py-2.5">User</th>
              <th className="px-4 py-2.5 font-mono">Role</th>
              <th className="px-4 py-2.5 font-mono">Action</th>
              <th className="px-4 py-2.5 font-mono">Target</th>
              <th className="px-4 py-2.5">Outcome</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#273442]">
            {data?.items?.map((a: any) => (
              <tr key={a.id} className="hover:bg-[#17222E]/60">
                <td className="px-4 py-2 font-mono text-[#94A2B2]">
                  {new Date(a.created_at).toLocaleString()}
                </td>
                <td className="px-4 py-2">{a.user_name}</td>
                <td className="px-4 py-2 font-mono">{a.role}</td>
                <td className="px-4 py-2 font-mono text-[#54B6D0]">{a.action}</td>
                <td className="px-4 py-2 font-mono text-[#94A2B2]">
                  {a.target_entity_type || "-"} {a.target_entity_id ? `(${a.target_entity_id.slice(0, 8)})` : ""}
                </td>
                <td className="px-4 py-2"><StatusBadge value={a.outcome} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function MyActivityPage() {
  const { data: sessions } = useQuery({
    queryKey: ["my-sessions"],
    queryFn: () => apiRequest<any[]>("/work-sessions/my"),
  });
  const { data: logs } = useQuery({
    queryKey: ["my-activity"],
    queryFn: () => apiRequest<any[]>("/admin/my-activity"),
  });

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <div className="janus-panel overflow-hidden">
        <div className="px-4 py-3 border-b border-[#273442] text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
          My Case Work Sessions
        </div>
        <div className="divide-y divide-[#273442]">
          {!sessions?.length ? (
            <div className="p-6 text-center text-xs text-[#94A2B2]">No work sessions recorded.</div>
          ) : (
            sessions.map((s) => (
              <div key={s.id} className="px-4 py-2.5 flex items-center justify-between text-xs">
                <div>
                  <span className="font-mono text-[#54B6D0] mr-2">{s.official_case_number}</span>
                  <span className="font-mono text-[#94A2B2]">
                    {new Date(s.started_at).toLocaleString()}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-mono">{s.duration_seconds}s</span>
                  <StatusBadge value={s.status} />
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="janus-panel overflow-hidden">
        <div className="px-4 py-3 border-b border-[#273442] text-xs font-semibold uppercase tracking-wider text-[#94A2B2]">
          My Recent Audited Operations
        </div>
        <div className="divide-y divide-[#273442]">
          {logs?.map((l) => (
            <div key={l.id} className="px-4 py-2.5 flex items-center justify-between text-xs">
              <span className="font-mono text-[#54B6D0]">{l.action}</span>
              <span className="font-mono text-[#94A2B2]">
                {new Date(l.created_at).toLocaleString()}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function SettingsPage() {
  const { data: rows, refetch } = useQuery({
    queryKey: ["app-settings"],
    queryFn: () => apiRequest<any[]>("/admin/settings"),
  });
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [backupMsg, setBackupMsg] = useState<string | null>(null);

  const handleSave = async () => {
    const parsed: Record<string, any> = {};
    Object.entries(edits).forEach(([k, v]) => {
      try {
        parsed[k] = JSON.parse(v);
      } catch {
        parsed[k] = v;
      }
    });
    await apiRequest("/admin/settings", {
      method: "PUT",
      body: JSON.stringify({ settings: parsed }),
    });
    setEdits({});
    refetch();
  };

  const handleBackup = async () => {
    const res = await apiRequest<any>("/admin/backup", { method: "POST" });
    setBackupMsg(`Backup created: ${res.backup_file} (SHA-256: ${res.sha256.slice(0, 16)}...)`);
  };

  return (
    <div className="space-y-4">
      <div className="janus-panel p-4 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold">Database Backup</h3>
          <p className="text-xs text-[#94A2B2]">
            Create a checksummed local database backup in storage/backups/.
          </p>
        </div>
        <button onClick={handleBackup} className="janus-btn-secondary text-xs">
          <HardDriveDownload className="w-4 h-4" /> Create Backup Now
        </button>
      </div>
      {backupMsg && (
        <div className="p-3 rounded bg-[#53C99A]/10 border border-[#53C99A]/40 text-xs font-mono text-[#53C99A]">
          {backupMsg}
        </div>
      )}

      <div className="janus-panel p-4 space-y-3">
        <div className="flex justify-between items-center">
          <h3 className="text-sm font-semibold">Application Configuration</h3>
          <button
            disabled={Object.keys(edits).length === 0}
            onClick={handleSave}
            className="janus-btn-primary text-xs"
          >
            <Save className="w-3.5 h-3.5" /> Save Changes
          </button>
        </div>
        <div className="space-y-2">
          {rows?.map((r) => (
            <div
              key={r.key}
              className="grid grid-cols-1 md:grid-cols-3 gap-3 items-center p-2.5 rounded bg-[#0D1219] border border-[#273442] text-xs"
            >
              <div>
                <div className="font-mono text-[#54B6D0]">{r.key}</div>
                <div className="text-[11px] text-[#94A2B2]">{r.description}</div>
              </div>
              <input
                value={edits[r.key] ?? JSON.stringify(r.value)}
                onChange={(e) => setEdits({ ...edits, [r.key]: e.target.value })}
                className="janus-input font-mono md:col-span-2"
              />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
