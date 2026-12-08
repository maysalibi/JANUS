import React, { useState } from "react";
import { Lock, AlertCircle, Eye } from "lucide-react";
import { apiRequest, ApiError } from "../services/api";
import { useAuth } from "../store/authContext";

interface PasswordReverifyModalProps {
  open: boolean;
  onClose: () => void;
  onVerified: (password: string) => Promise<void> | void;
  reason?: string;
}

export function PasswordReverifyModal({
  open,
  onClose,
  onVerified,
  reason = "protected_identity_reveal",
}: PasswordReverifyModalProps) {
  const { t } = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiRequest("/auth/reverify", {
        method: "POST",
        body: JSON.stringify({ password, reason }),
      });
      await onVerified(password);
      setPassword("");
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
      <div className="janus-panel max-w-md w-full p-6 shadow-2xl">
        <div className="flex items-center gap-2.5 text-[#E6B35B] mb-2">
          <Lock className="w-5 h-5" />
          <h2 className="text-base font-semibold text-[#E8EDF3]">{t("reverifyTitle")}</h2>
        </div>
        <p className="text-xs text-[#94A2B2] mb-4">{t("reverifySubtitle")}</p>

        {error && (
          <div className="mb-3 p-2.5 rounded bg-[#D96D76]/10 border border-[#D96D76]/40 flex items-center gap-2 text-xs text-[#D96D76]">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="password"
            required
            autoFocus
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter current password"
            className="janus-input"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setPassword("");
                setError(null);
                onClose();
              }}
              className="janus-btn-secondary"
            >
              {t("cancel")}
            </button>
            <button type="submit" disabled={loading} className="janus-btn-primary">
              <Eye className="w-4 h-4" />
              {loading ? "Verifying..." : t("verifyAndReveal")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
