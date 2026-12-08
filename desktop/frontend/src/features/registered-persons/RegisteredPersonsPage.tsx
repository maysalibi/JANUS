import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Plus, Search, UserX, ShieldAlert } from "lucide-react";
import { apiRequest, ApiError } from "../../services/api";
import { useAuth } from "../../store/authContext";
import { AuthImage } from "../../components/AuthImage";
import { StatusBadge } from "../../components/StatusBadge";
import { PasswordReverifyModal } from "../../components/PasswordReverifyModal";

export function RegisteredPersonsPage() {
  const { hasPermission } = useAuth();
  const qc = useQueryClient();

  const [q, setQ] = useState("");
  const [nidSearch, setNidSearch] = useState("");
  const [page, setPage] = useState(1);
  const [showAdd, setShowAdd] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [revealedData, setRevealedData] = useState<any | null>(null);
  const [reverifyOpen, setReverifyOpen] = useState(false);

  // Add form state
  const [form, setForm] = useState({
    national_id: "",
    first_name: "",
    family_name: "",
    father_name: "",
    mother_name: "",
    address: "",
    date_of_birth: "",
  });
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["persons", q, nidSearch, page],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: "20" });
      if (q.trim()) params.set("q", q.trim());
      if (nidSearch.trim()) params.set("national_id", nidSearch.trim());
      return apiRequest<any>(`/persons?${params.toString()}`);
    },
  });

  const { data: detail } = useQuery({
    queryKey: ["person-detail", selectedId],
    queryFn: () => apiRequest<any>(`/persons/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!photoFile) {
      setFormError("A facial photograph is required.");
      return;
    }
    setFormError(null);
    setSaving(true);
    try {
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => {
        if (v) fd.append(k, v);
      });
      fd.append("photo", photoFile);
      await apiRequest("/persons", { method: "POST", body: fd });
      setShowAdd(false);
      setForm({
        national_id: "",
        first_name: "",
        family_name: "",
        father_name: "",
        mother_name: "",
        address: "",
        date_of_birth: "",
      });
      setPhotoFile(null);
      qc.invalidateQueries({ queryKey: ["persons"] });
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to create record");
    } finally {
      setSaving(false);
    }
  };

  const handleRevealVerified = async (password: string) => {
    if (!selectedId) return;
    const res = await apiRequest<any>(`/persons/${selectedId}/reveal`, {
      method: "POST",
      body: JSON.stringify({ password, reason: "registered_person_detail_inspection" }),
    });
    setRevealedData(res);
  };

  const handleDeactivate = async (personId: string) => {
    await apiRequest(`/persons/${personId}/deactivate`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["persons"] });
    qc.invalidateQueries({ queryKey: ["person-detail", personId] });
  };

  return (
    <div className="space-y-4">
      <div className="janus-panel p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 flex-1">
          <div className="relative min-w-[220px] flex-1 max-w-xs">
            <Search className="w-4 h-4 text-[#94A2B2] absolute left-3 top-2.5" />
            <input
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Search name or internal ref..."
              className="janus-input pl-9"
            />
          </div>
          {hasPermission("search_by_national_id") && (
            <input
              value={nidSearch}
              onChange={(e) => {
                setNidSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Exact National ID..."
              className="janus-input max-w-[200px] font-mono"
            />
          )}
        </div>

        {hasPermission("manage_persons") && (
          <button onClick={() => setShowAdd(true)} className="janus-btn-primary">
            <Plus className="w-4 h-4" />
            Add Registered Person
          </button>
        )}
      </div>

      <div className="janus-panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#0D1219] text-[#94A2B2] border-b border-[#273442]">
              <tr>
                <th className="px-4 py-2.5">Photo</th>
                <th className="px-4 py-2.5 font-mono">Internal Ref</th>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5 font-mono">Masked National ID</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Biometric</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#273442]">
              {isLoading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-[#94A2B2] font-mono">
                    LOADING RECORDS...
                  </td>
                </tr>
              ) : !data?.items?.length ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-[#94A2B2]">
                    No registered-person records found.
                  </td>
                </tr>
              ) : (
                data.items.map((p: any) => (
                  <tr key={p.id} className="hover:bg-[#17222E]/60">
                    <td className="px-4 py-2">
                      <AuthImage
                        apiPath={`/persons/${p.id}/photo`}
                        alt={p.internal_ref}
                        className="w-10 h-10 rounded object-cover border border-[#273442]"
                      />
                    </td>
                    <td className="px-4 py-2 font-mono text-[#54B6D0]">{p.internal_ref}</td>
                    <td className="px-4 py-2 font-medium">
                      {p.first_name} {p.family_name}
                    </td>
                    <td className="px-4 py-2 font-mono text-[#94A2B2]">{p.national_id_masked}</td>
                    <td className="px-4 py-2"><StatusBadge value={p.status} /></td>
                    <td className="px-4 py-2"><StatusBadge value={p.biometric_status} /></td>
                    <td className="px-4 py-2 text-right">
                      <button
                        onClick={() => {
                          setSelectedId(p.id);
                          setRevealedData(null);
                        }}
                        className="text-xs text-[#54B6D0] hover:underline"
                      >
                        Inspect Record
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        {data && data.total > 20 && (
          <div className="px-4 py-3 border-t border-[#273442] flex items-center justify-between text-xs text-[#94A2B2]">
            <span>
              Page {page} of {Math.ceil(data.total / 20)} ({data.total} total)
            </span>
            <div className="flex gap-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="janus-btn-secondary py-1 px-2.5 text-xs"
              >
                Prev
              </button>
              <button
                disabled={page * 20 >= data.total}
                onClick={() => setPage((p) => p + 1)}
                className="janus-btn-secondary py-1 px-2.5 text-xs"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Add Person Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-40 bg-black/75 flex items-center justify-center p-4">
          <div className="janus-panel max-w-lg w-full p-6 space-y-4">
            <h2 className="text-base font-semibold">Register New Person</h2>
            {formError && (
              <div className="p-2.5 rounded bg-[#D96D76]/10 border border-[#D96D76]/40 text-xs text-[#D96D76]">
                {formError}
              </div>
            )}
            <form onSubmit={handleCreate} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-[#94A2B2] mb-1">National ID *</label>
                  <input
                    required
                    value={form.national_id}
                    onChange={(e) => setForm({ ...form, national_id: e.target.value })}
                    className="janus-input font-mono"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#94A2B2] mb-1">Date of Birth</label>
                  <input
                    type="date"
                    value={form.date_of_birth}
                    onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
                    className="janus-input"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#94A2B2] mb-1">First Name *</label>
                  <input
                    required
                    value={form.first_name}
                    onChange={(e) => setForm({ ...form, first_name: e.target.value })}
                    className="janus-input"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#94A2B2] mb-1">Family Name *</label>
                  <input
                    required
                    value={form.family_name}
                    onChange={(e) => setForm({ ...form, family_name: e.target.value })}
                    className="janus-input"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#94A2B2] mb-1">Father's Name</label>
                  <input
                    value={form.father_name}
                    onChange={(e) => setForm({ ...form, father_name: e.target.value })}
                    className="janus-input"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#94A2B2] mb-1">Mother's Name</label>
                  <input
                    value={form.mother_name}
                    onChange={(e) => setForm({ ...form, mother_name: e.target.value })}
                    className="janus-input"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Address</label>
                <input
                  value={form.address}
                  onChange={(e) => setForm({ ...form, address: e.target.value })}
                  className="janus-input"
                />
              </div>
              <div>
                <label className="block text-xs text-[#94A2B2] mb-1">Facial Photograph *</label>
                <input
                  type="file"
                  accept="image/*"
                  required
                  onChange={(e) => setPhotoFile(e.target.files?.[0] || null)}
                  className="text-xs text-[#94A2B2]"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowAdd(false)} className="janus-btn-secondary">
                  Cancel
                </button>
                <button type="submit" disabled={saving} className="janus-btn-primary">
                  {saving ? "Encrypting & Indexing..." : "Save Record"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Person Detail Modal */}
      {selectedId && detail && (
        <div className="fixed inset-0 z-40 bg-black/75 flex items-center justify-center p-4">
          <div className="janus-panel max-w-2xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-[#54B6D0]">{detail.internal_ref}</div>
                <h2 className="text-lg font-semibold">
                  {detail.first_name} {detail.family_name}
                </h2>
              </div>
              <button
                onClick={() => {
                  setSelectedId(null);
                  setRevealedData(null);
                }}
                className="janus-btn-secondary py-1 px-2.5 text-xs"
              >
                Close
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <AuthImage
                  apiPath={`/persons/${detail.id}/photo`}
                  alt={detail.internal_ref}
                  className="w-full aspect-square object-cover rounded border border-[#273442]"
                />
              </div>
              <div className="md:col-span-2 space-y-2.5 text-xs">
                <div className="flex items-center justify-between p-2.5 rounded bg-[#0D1219] border border-[#273442]">
                  <div>
                    <div className="text-[#94A2B2]">National Identity Number</div>
                    <div className="font-mono text-sm text-[#E8EDF3] mt-0.5">
                      {revealedData ? revealedData.national_id : detail.national_id_masked}
                    </div>
                  </div>
                  {hasPermission("reveal_sensitive_identity") ? (
                    <button
                      onClick={() => setReverifyOpen(true)}
                      className="janus-btn-secondary py-1.5 px-3 text-xs"
                      title="Re-verify password to reveal protected fields"
                    >
                      <Eye className="w-3.5 h-3.5 text-[#E6B35B]" />
                      Reveal
                    </button>
                  ) : (
                    <span className="text-[10px] font-mono text-[#94A2B2] flex items-center gap-1">
                      <ShieldAlert className="w-3.5 h-3.5" /> Restricted
                    </span>
                  )}
                </div>

                {revealedData && (
                  <div className="p-3 rounded bg-[#E6B35B]/10 border border-[#E6B35B]/30 space-y-1">
                    <div className="text-[10px] font-mono text-[#E6B35B] uppercase">
                      Audited Protected Identity Fields
                    </div>
                    <div>Father: {revealedData.father_name || "N/A"}</div>
                    <div>Mother: {revealedData.mother_name || "N/A"}</div>
                    <div>Address: {revealedData.address || "N/A"}</div>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-2 pt-1">
                  <div className="p-2 rounded bg-[#0D1219] border border-[#273442]">
                    <div className="text-[#94A2B2]">Record Status</div>
                    <div className="mt-1"><StatusBadge value={detail.status} /></div>
                  </div>
                  <div className="p-2 rounded bg-[#0D1219] border border-[#273442]">
                    <div className="text-[#94A2B2]">Biometric Status</div>
                    <div className="mt-1"><StatusBadge value={detail.biometric_status} /></div>
                  </div>
                </div>

                {detail.status === "ACTIVE" && hasPermission("manage_persons") && (
                  <button
                    onClick={() => handleDeactivate(detail.id)}
                    className="janus-btn-danger text-xs mt-2"
                  >
                    <UserX className="w-3.5 h-3.5" />
                    Deactivate Record
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      <PasswordReverifyModal
        open={reverifyOpen}
        onClose={() => setReverifyOpen(false)}
        onVerified={handleRevealVerified}
      />
    </div>
  );
}
