import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "../store/authContext";
import { LoginPage } from "../features/authentication/LoginPage";
import { AppLayout } from "../layouts/AppLayout";
import { PasswordReverifyModal } from "../components/PasswordReverifyModal";

describe("JANUS Frontend Core Tests", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    sessionStorage.clear();
  });

  it("renders LoginPage and supports EN/FR/AR RTL switching", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ needs_bootstrap: false }),
    } as Response);

    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </QueryClientProvider>
    );

    expect(screen.getByText("JANUS")).toBeInTheDocument();
    const arBtn = screen.getByRole("button", { name: "ar" });
    fireEvent.click(arBtn);
    expect(document.documentElement.dir).toBe("rtl");

    const enBtn = screen.getByRole("button", { name: "en" });
    fireEvent.click(enBtn);
    expect(document.documentElement.dir).toBe("ltr");
  });

  it("renders PasswordReverifyModal and calls backend reverify before onVerified", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ verified: true, verified_at: "2026-12-08T22:00:00Z" }),
    } as Response);

    const onVerified = vi.fn();
    const onClose = vi.fn();

    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <PasswordReverifyModal open={true} onClose={onClose} onVerified={onVerified} />
        </AuthProvider>
      </QueryClientProvider>
    );

    const input = screen.getByPlaceholderText("Enter current password");
    fireEvent.change(input, { target: { value: "MySecretPass!2026" } });
    fireEvent.submit(input.closest("form")!);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "http://127.0.0.1:8742/api/v1/auth/reverify",
        expect.objectContaining({ method: "POST" })
      );
      expect(onVerified).toHaveBeenCalledWith("MySecretPass!2026");
    });
  });

  it("displays role-specific navigation for Expert vs Admin", async () => {
    // Mock Expert session
    sessionStorage.setItem("janus_token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (url: any) => {
      if (String(url).includes("/auth/bootstrap-status")) {
        return { ok: true, status: 200, json: async () => ({ needs_bootstrap: false }) } as Response;
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          id: "u1",
          username: "expert.sara",
          email: "sara@janus.local",
          full_name: "Dr. Sara Amrani",
          role: "EXPERT",
          is_active: true,
          must_change_password: false,
          preferred_locale: "en",
          permissions: ["manage_cases", "run_recognition"],
        }),
      } as Response;
    });

    render(
      <QueryClientProvider client={new QueryClient()}>
        <AuthProvider>
          <AppLayout activeSection="dashboard" onNavigate={() => {}} pageTitle="Command Center">
            <div>Workspace</div>
          </AppLayout>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Command Center", { selector: "span" })).toBeInTheDocument();
      expect(screen.getByText("Facial Recognition")).toBeInTheDocument();
      expect(screen.queryByText("Expert Management")).not.toBeInTheDocument();
    });
  });
});
