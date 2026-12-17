"use client";

import { Suspense, useEffect } from "react";

import { TooltipProvider } from "@/components/ui/overlay";
import { ToastProvider } from "@/components/ui/toast";

import { Navbar } from "./navbar";
import { HistoryRecorder, ShellProvider } from "./shell-state";
import { DesktopSidebar, MobileSidebar } from "./sidebar";

/**
 * Lives in the root layout, so the sidebar and navbar stay mounted across navigations;
 * only `children` (the page) changes.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  // The shell has hydrated: controls work now, so the first-load screen can go (see app-loader.tsx).
  useEffect(() => {
    document.documentElement.setAttribute("data-ready", "");
  }, []);
  return (
    <ToastProvider>
      <TooltipProvider delay={400}>
        <ShellProvider>
          <Suspense fallback={null}>
            <HistoryRecorder />
          </Suspense>
          <div className="flex min-h-dvh">
            <DesktopSidebar />
            <MobileSidebar />
            <div className="flex min-w-0 flex-1 flex-col">
              <Navbar />
              <main id="main" tabIndex={-1} className="min-w-0 flex-1 p-4 outline-none sm:p-6">
                {children}
              </main>
            </div>
          </div>
        </ShellProvider>
      </TooltipProvider>
    </ToastProvider>
  );
}
