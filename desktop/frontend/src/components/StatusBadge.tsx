import React from "react";

const TONE_MAP: Record<string, string> = {
  OPEN: "bg-[#54B6D0]/15 text-[#54B6D0] border-[#54B6D0]/40",
  IN_PROGRESS: "bg-[#E6B35B]/15 text-[#E6B35B] border-[#E6B35B]/40",
  CLOSED: "bg-[#94A2B2]/15 text-[#94A2B2] border-[#94A2B2]/40",
  ACTIVE: "bg-[#53C99A]/15 text-[#53C99A] border-[#53C99A]/40",
  INDEXED: "bg-[#53C99A]/15 text-[#53C99A] border-[#53C99A]/40",
  COMPLETED: "bg-[#53C99A]/15 text-[#53C99A] border-[#53C99A]/40",
  SUCCESS: "bg-[#53C99A]/15 text-[#53C99A] border-[#53C99A]/40",
  EXPERT_CONFIRMED_ASSOCIATION: "bg-[#53C99A]/15 text-[#53C99A] border-[#53C99A]/40",
  CANDIDATES_FOUND: "bg-[#54B6D0]/15 text-[#54B6D0] border-[#54B6D0]/40",
  SELECTED: "bg-[#54B6D0]/15 text-[#54B6D0] border-[#54B6D0]/40",
  PENDING: "bg-[#94A2B2]/15 text-[#94A2B2] border-[#94A2B2]/40",
  RUNNING: "bg-[#54B6D0]/15 text-[#54B6D0] border-[#54B6D0]/40",
  REQUIRES_REVIEW: "bg-[#E6B35B]/15 text-[#E6B35B] border-[#E6B35B]/40",
  NEEDS_REVIEW: "bg-[#E6B35B]/15 text-[#E6B35B] border-[#E6B35B]/40",
  INCONCLUSIVE: "bg-[#E6B35B]/15 text-[#E6B35B] border-[#E6B35B]/40",
  NO_SUPPORTED_MATCH: "bg-[#94A2B2]/15 text-[#94A2B2] border-[#94A2B2]/40",
  FAILED: "bg-[#D96D76]/15 text-[#D96D76] border-[#D96D76]/40",
  DENIED: "bg-[#D96D76]/15 text-[#D96D76] border-[#D96D76]/40",
  INACTIVE: "bg-[#D96D76]/15 text-[#D96D76] border-[#D96D76]/40",
  REJECTED: "bg-[#D96D76]/15 text-[#D96D76] border-[#D96D76]/40",
};

export function StatusBadge({ value }: { value: string }) {
  const cls =
    TONE_MAP[value] || "bg-[#17222E] text-[#94A2B2] border-[#273442]";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded border text-[10px] font-mono uppercase tracking-wider ${cls}`}
    >
      {value.replace(/_/g, " ")}
    </span>
  );
}
