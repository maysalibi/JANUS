import React, { useState } from "react";
import { Shield, Lock, AlertCircle, UserCheck } from "lucide-react";
import { useAuth } from "../../store/authContext";
import { ApiError } from "../../services/api";

export function LoginPage() {
  const { needsBootstrap, login, bootstrapAdmin, t, locale, setLocale } = useAuth();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (needsBootstrap) {
        await bootstrapAdmin({
          username: identifier,
          email,
          full_name: fullName,
          password,
        });
      } else {
        await login(identifier, password);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#080B10] flex flex-col justify-between p-6">
      <div className="flex justify-between items-center max-w-6xl w-full mx-auto">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded bg-[#111923] border border-[#273442] flex items-center justify-center">
            <Shield className="w-5 h-5 text-[#54B6D0]" />
          </div>
          <div>
            <div className="font-mono text-sm font-semibold tracking-widest text-[#E8EDF3]">
              JANUS
            </div>
            <div className="text-[11px] text-[#94A2B2] tracking-wider">
              {t("tagline")}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1 bg-[#111923] border border-[#273442] rounded p-1">
          {(["en", "fr", "ar"] as const).map((loc) => (
            <button
              key={loc}
              type="button"
              onClick={() => setLocale(loc)}
              className={`px-2.5 py-1 rounded text-xs font-mono uppercase transition-colors ${
                locale === loc
                  ? "bg-[#54B6D0] text-[#080B10] font-semibold"
                  : "text-[#94A2B2] hover:text-[#E8EDF3]"
              }`}
            >
              {loc}
            </button>
          ))}
        </div>
      </div>

      <div className="max-w-md w-full mx-auto janus-panel p-8 shadow-2xl">
        <div className="mb-6">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded bg-[#17222E] border border-[#273442] text-[11px] font-mono text-[#54B6D0] mb-3">
            <Lock className="w-3.5 h-3.5" />
            {needsBootstrap ? "INITIAL SYSTEM SETUP" : "AUTHORIZED ACCESS ONLY"}
          </div>
          <h1 className="text-xl font-semibold text-[#E8EDF3]">
            {needsBootstrap ? "Initialize Administrator Account" : t("signIn")}
          </h1>
          <p className="text-xs text-[#94A2B2] mt-1">{t("appFullName")}</p>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded bg-[#D96D76]/10 border border-[#D96D76]/40 flex items-start gap-2.5 text-xs text-[#D96D76]">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {needsBootstrap && (
            <>
              <div>
                <label className="block text-xs font-medium text-[#94A2B2] mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="janus-input"
                  placeholder="Dr. Nadia Mansouri"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#94A2B2] mb-1.5">
                  Email Address
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="janus-input"
                  placeholder="admin@institution.local"
                />
              </div>
            </>
          )}

          <div>
            <label className="block text-xs font-medium text-[#94A2B2] mb-1.5">
              {needsBootstrap ? "Administrator Username" : t("usernameOrEmail")}
            </label>
            <input
              type="text"
              required
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              className="janus-input font-mono"
              placeholder={needsBootstrap ? "admin.janus" : "username or email"}
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[#94A2B2] mb-1.5">
              {t("password")}
            </label>
            <input
              type="password"
              required
              minLength={needsBootstrap ? 10 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="janus-input"
              placeholder={needsBootstrap ? "Minimum 10 characters" : "••••••••••••"}
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="janus-btn-primary w-full py-2.5 mt-2"
          >
            <UserCheck className="w-4 h-4" />
            {submitting
              ? "Authenticating..."
              : needsBootstrap
              ? "Create Administrator & Sign In"
              : t("signIn")}
          </button>
        </form>
      </div>

      <div className="text-center text-[11px] font-mono text-[#94A2B2]/70 max-w-6xl w-full mx-auto">
        LOCAL-FIRST INSTITUTIONAL WORKSTATION · ALL ACCESS AND OPERATIONS ARE AUDITED
      </div>
    </div>
  );
}
