import React, { useState } from "react";
import { useAuth } from "./store/authContext";
import { LoginPage } from "./features/authentication/LoginPage";
import { AppLayout, type NavSection } from "./layouts/AppLayout";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { RegisteredPersonsPage } from "./features/registered-persons/RegisteredPersonsPage";
import { ImportsAndIndexPage } from "./features/imports/ImportsAndIndexPage";
import { CasesPage } from "./features/investigations/CasesPage";
import { EvidencePage } from "./features/evidence/EvidencePage";
import { VideoAnalysisPage } from "./features/video-analysis/VideoAnalysisPage";
import { EnhancementPage } from "./features/image-enhancement/EnhancementPage";
import { RecognitionPage } from "./features/facial-recognition/RecognitionPage";
import { ReportsPage } from "./features/reports/ReportsPage";
import { ExpertsPage } from "./features/experts/ExpertsPage";
import { AuditPage, MyActivityPage, SettingsPage } from "./features/audit/AuditAndSettingsPage";

export default function App() {
  const { user, loading, t } = useAuth();
  const [activeSection, setActiveSection] = useState<NavSection>("dashboard");
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="h-screen bg-[#080B10] flex items-center justify-center text-xs font-mono text-[#94A2B2]">
        INITIALIZING JANUS WORKSTATION...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  const openCase = (caseId: string) => {
    setSelectedCaseId(caseId);
    setActiveSection("cases");
  };

  const titles: Record<NavSection, string> = {
    dashboard: user.role === "ADMIN" ? t("adminDashboard") : t("commandCenter"),
    persons: t("registeredPersons"),
    imports: t("importCenter"),
    "biometric-index": t("biometricIndex"),
    cases: t("investigationCases"),
    evidence: t("evidenceManagement"),
    "video-analysis": t("videoAnalysis"),
    "image-enhancement": t("imageEnhancement"),
    "facial-recognition": t("facialRecognition"),
    reports: t("reports"),
    experts: t("expertManagement"),
    audit: t("systemAudit"),
    activity: t("myActivity"),
    settings: t("systemConfig"),
  };

  return (
    <AppLayout
      activeSection={activeSection}
      onNavigate={(sec) => {
        setActiveSection(sec);
        if (sec !== "cases") setSelectedCaseId(null);
      }}
      pageTitle={titles[activeSection]}
      pageSubtitle={t("tagline")}
    >
      {activeSection === "dashboard" && <DashboardPage onOpenCase={openCase} />}
      {activeSection === "persons" && <RegisteredPersonsPage />}
      {activeSection === "imports" && <ImportsAndIndexPage mode="imports" />}
      {activeSection === "biometric-index" && <ImportsAndIndexPage mode="index" />}
      {activeSection === "cases" && (
        <CasesPage selectedCaseId={selectedCaseId} onSelectCase={setSelectedCaseId} />
      )}
      {activeSection === "evidence" && <EvidencePage />}
      {activeSection === "video-analysis" && <VideoAnalysisPage />}
      {activeSection === "image-enhancement" && <EnhancementPage />}
      {activeSection === "facial-recognition" && <RecognitionPage />}
      {activeSection === "reports" && <ReportsPage />}
      {activeSection === "experts" && <ExpertsPage />}
      {activeSection === "audit" && <AuditPage />}
      {activeSection === "activity" && <MyActivityPage />}
      {activeSection === "settings" && <SettingsPage />}
    </AppLayout>
  );
}
