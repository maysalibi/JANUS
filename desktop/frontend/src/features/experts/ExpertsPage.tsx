import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus, ShieldCheck, ShieldOff } from "lucide-react";
import { apiRequest, ApiError } from "../../services/api";
import { StatusBadge } from "../../components/StatusBadge";

export function ExpertsPage() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    username: "",
    email: "",
    full_name: "",
    badge_number: "",
    department: "",
    role: "EXPERT",
    password: "",
  });
  const [err, setErr] = useState<string | null>(null);

  const { data: users } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => apiRequest<any[]>("/admin/users"),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiRequest("/admin/users", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setShowCreate(false);
      setForm({
        username: "",
        email: "",
        full_name: "",
        badge_number: "",
        department: "",
        role: "EXPERT",
        password: "",
      });
      qc.invalidateQueries({ queryKey: ["admin-users"] });
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : "Failed to create account");
    }
  };

  const toggleActive = async (u: any) => {
    await apiRequest(`/admin/users/${u.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: !u.is_active }),
    });
    qc.invalidateQueries({ queryKey: ["admin-users"] });
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div className="text-xs text-[#94A2B2]">
          Manage authorized investigator and administrator accounts. Passwords are Argon2id-hashed and never exposed.
        </div>
        <button onClick={() => setShowCreate(true)} className="janus-btn-primary text-xs">
          <UserPlus className="w-4 h-4" /> Create Account
        </button>
      </div>

      <div className="janus-panel overflow-hidden">
        <table className="w-full text-xs text-left">
          <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
            <tr>
              <th className="px-4 py-2.5">Name</th>
              <th className="px-4 py-2.5 font-mono">Username</th>
              <th className="px-4 py-2.5">Role</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5 font-mono">Cases / Searches</th>
              <th className="px-4 py-2.5 font-mono">Session Time</th>
              <th className="px-4 py-2.5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#273442]">
            {users?.map((u) => (
              <tr key={u.id} className="hover:bg-[#17222E]/60">
                <td className="px-4 py-2.5 font-medium">{u.full_name}</td>
                <td className="px-4 py-2.5 font-mono text-[#54B6D0]">{u.username}</td>
                <td className="px-4 py-2.5 font-mono">{u.role}</td>
                <td className="px-4 py-2.5">
                  <StatusBadge value={u.is_active ? "ACTIVE" : "INACTIVE"} />
                </td>
                <td className="px-4 py-2.5 font-mono">
                  {u.assigned_cases} / {u.searches_count}
                </td>
                <td className="px-4 py-2.5 font-mono text-[#94A2B2]">
                  {Math.round(u.recorded_session_seconds / 60)}m
                </td>
                <td className="px-4 py-2.5 text-right">
                  <button
                    onClick={() => toggleActive(u)}
                    className={`inline-flex items-center gap-1 text-xs hover:underline ${
                      u.is_active ? "text-[#D96D76]" : "text-[#53C99A]"
                    }`}
                  >
                    {u.is_active ? (
                      <>
                        <ShieldOff className="w-3.5 h-3.5" /> Deactivate
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="w-3.5 h-3.5" /> Activate
                      </>
                    )}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-40 bg-black/75 flex items-center justify-center p-4">
          <div className="janus-panel max-w-md w-full p-6 space-y-4">
            <h2 className="text-base font-semibold">Create Authorized Account</h2>
            {err && (
              <div className="p-2 rounded bg-[#D96D76]/10 border border-[#D96D76]/40 text-xs text-[#D96D76]">
                {err}
              </div>
            )}
            <form onSubmit={handleCreate} className="space-y-3">
              <input
                required
                placeholder="Full Name"
                value={form.full_name}
                onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                className="janus-input"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  required
                  placeholder="Username"
                  value={form.username}
                  onChange={(e) => setForm({ ...form, username: e.target.value })}
                  className="janus-input font-mono"
                />
                <input
                  required
                  type="email"
                  placeholder="Email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="janus-input"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input
                  placeholder="Badge #"
                  value={form.badge_number}
                  onChange={(e) => setForm({ ...form, badge_number: e.target.value })}
                  className="janus-input font-mono"
                />
                <select
                  value={form.role}
                  onChange={(e) => setForm({ ...form, role: e.target.value })}
                  className="janus-input"
                >
                  <option value="EXPERT">EXPERT</option>
                  <option value="ADMIN">ADMIN</option>
                </select>
              </div>
              <input
                required
                type="password"
                minLength={10}
                placeholder="Initial Password (min 10 chars)"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                className="janus-input"
              />
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowCreate(false)} className="janus-btn-secondary">
                  Cancel
                </button>
                <button type="submit" className="janus-btn-primary">
                  Create Account
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
