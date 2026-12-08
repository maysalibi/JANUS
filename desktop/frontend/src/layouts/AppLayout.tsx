import React from "react";
import {
  LayoutDashboard,
  Users,
  Database,
  Upload,
  FolderOpen,
  Film,
  Sliders,
  ScanFace,
  Briefcase,
  FileText,
  Activity,
  ShieldAlert,
  Settings,
  LogOut,
  Shield,
  Cpu,
} from "lucide-react";
import { useAuth } from "../store/authContext";

export type NavSection =
  | "dashboard"
  | "persons"
  | "imports"
  | "biometric-index"
  | "cases"
  | "evidence"
  | "video-analysis"
  | "image-enhancement"
  | "facial-recognition"
  | "reports"
  | "experts"
  | "audit"
  | "activity"
  | "settings";

interface AppLayoutProps {
  activeSection: NavSection;
  onNavigate: (section: NavSection) => void;
  pageTitle: string;
  pageSubtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export function AppLayout({
  activeSection,
  onNavigate,
  pageTitle,
  pageSubtitle,
  actions,
  children,
}: AppLayoutProps) {
  const { user, logout, t, locale, setLocale } = useAuth();
  const isAdmin = user?.role === "ADMIN";

  const expertNav: { id: NavSection; label: string; icon: React.ReactNode }[] = [
    { id: "dashboard", label: t("commandCenter"), icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: "cases", label: t("investigationCases"), icon: <Briefcase className="w-4 h-4" /> },
    { id: "evidence", label: t("evidenceManagement"), icon: <FolderOpen className="w-4 h-4" /> },
    { id: "video-analysis", label: t("videoAnalysis"), icon: <Film className="w-4 h-4" /> },
    { id: "image-enhancement", label: t("imageEnhancement"), icon: <Sliders className="w-4 h-4" /> },
    { id: "facial-recognition", label: t("facialRecognition"), icon: <ScanFace className="w-4 h-4" /> },
    { id: "persons", label: t("registeredPersons"), icon: <Database className="w-4 h-4" /> },
    { id: "reports", label: t("reports"), icon: <FileText className="w-4 h-4" /> },
    { id: "activity", label: t("myActivity"), icon: <Activity className="w-4 h-4" /> },
  ];

  const adminNav: { id: NavSection; label: string; icon: React.ReactNode }[] = [
    { id: "dashboard", label: t("adminDashboard"), icon: <LayoutDashboard className="w-4 h-4" /> },
    { id: "experts", label: t("expertManagement"), icon: <Users className="w-4 h-4" /> },
    { id: "persons", label: t("registeredPersons"), icon: <Database className="w-4 h-4" /> },
    { id: "imports", label: t("importCenter"), icon: <Upload className="w-4 h-4" /> },
    { id: "biometric-index", label: t("biometricIndex"), icon: <Cpu className="w-4 h-4" /> },
    { id: "cases", label: t("investigationCases"), icon: <Briefcase className="w-4 h-4" /> },
    { id: "evidence", label: t("evidenceManagement"), icon: <FolderOpen className="w-4 h-4" /> },
    { id: "audit", label: t("systemAudit"), icon: <ShieldAlert className="w-4 h-4" /> },
    { id: "reports", label: t("reports"), icon: <FileText className="w-4 h-4" /> },
    { id: "settings", label: t("systemConfig"), icon: <Settings className="w-4 h-4" /> },
  ];

  const navItems = isAdmin ? adminNav : expertNav;

  return (
    <div className="h-screen flex bg-[#080B10] text-[#E8EDF3] overflow-hidden">
      {/* Persistent Sidebar */}
      <aside className="w-64 shrink-0 bg-[#0A0F16] border-e border-[#273442] flex flex-col">
        <div className="h-14 px-4 border-b border-[#273442] flex items-center gap-3">
          <div className="w-8 h-8 rounded bg-[#111923] border border-[#273442] flex items-center justify-center">
            <Shield className="w-4 h-4 text-[#54B6D0]" />
          </div>
          <div className="min-w-0">
            <div className="font-mono text-sm font-semibold tracking-widest text-[#E8EDF3]">
              JANUS
            </div>
            <div className="text-[10px] font-mono text-[#94A2B2] truncate">
              {isAdmin ? "ADMINISTRATION" : "INVESTIGATION"}
            </div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-3 space-y-1">
          {navItems.map((item) => {
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2 rounded text-xs font-medium transition-colors ${
                  active
                    ? "bg-[#17222E] text-[#54B6D0] border border-[#273442]"
                    : "text-[#94A2B2] hover:text-[#E8EDF3] hover:bg-[#111923]"
                }`}
              >
                {item.icon}
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-[#273442] space-y-2">
          <div className="px-2 py-1.5 rounded bg-[#111923] border border-[#273442]">
            <div className="text-xs font-medium text-[#E8EDF3] truncate">{user?.full_name}</div>
            <div className="text-[10px] font-mono text-[#94A2B2] flex items-center justify-between mt-0.5">
              <span>{user?.username}</span>
              <span className="text-[#54B6D0]">{user?.role}</span>
            </div>
          </div>
          <button
            onClick={logout}
            className="w-full flex items-center justify-center gap-2 px-3 py-1.5 rounded text-xs text-[#94A2B2] hover:text-[#D96D76] hover:bg-[#111923] transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>{t("signOut")}</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-14 shrink-0 bg-[#0D1219] border-b border-[#273442] px-6 flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-sm font-semibold text-[#E8EDF3] truncate">{pageTitle}</h1>
            {pageSubtitle && (
              <p className="text-[11px] text-[#94A2B2] truncate">{pageSubtitle}</p>
            )}
          </div>
          <div className="flex items-center gap-3">
            {actions}
            <div className="flex items-center gap-0.5 bg-[#080B10] border border-[#273442] rounded p-0.5">
              {(["en", "fr", "ar"] as const).map((loc) => (
                <button
                  key={loc}
                  type="button"
                  onClick={() => setLocale(loc)}
                  className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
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
        </header>

        <main className="flex-1 overflow-y-auto p-6 bg-[#080B10]">{children}</main>
      </div>
    </div>
  );
}
