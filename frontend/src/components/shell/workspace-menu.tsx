"use client";

import { BookOpen, Building2, ChevronDown, CircleCheck, CircleX, Code2, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";

import { buttonVariants } from "@/components/ui/button";
import { Menu } from "@/components/ui/overlay";
import { API_BASE_URL, getReadiness, type ReadinessResponse } from "@/lib/api/client";
import { humanize } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * The app has no sign-in (authentication is out of the assessment's scope), so this menu shows
 * the workspace instead of inventing a user. Health comes from the API's /ready endpoint.
 */
export function WorkspaceMenu() {
  const [health, setHealth] = useState<ReadinessResponse | "unreachable" | undefined>();
  const [tick, setTick] = useState(0);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const ctrl = new AbortController();
    getReadiness(ctrl.signal)
      .then(setHealth)
      .catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === "AbortError")) setHealth("unreachable");
      });
    return () => ctrl.abort();
  }, [open, tick]);

  const ok = health && health !== "unreachable" && health.status === "ready";

  return (
    <Menu.Root open={open} onOpenChange={setOpen}>
      <Menu.Trigger
        className={cn(buttonVariants({ variant: "ghost" }), "h-10 gap-2 px-2")}
        aria-label="Workspace menu"
      >
        <span className="flex size-8 items-center justify-center rounded-full bg-brand-primary text-button-primary-text">
          <Building2 className="size-4" aria-hidden="true" />
        </span>
        <span className="hidden text-left leading-tight md:block">
          <span className="block text-[13px] font-semibold text-foreground">Cottage workspace</span>
          <span className="block text-[11px] font-normal text-muted-foreground">Document Intelligence</span>
        </span>
        <ChevronDown className="hidden size-4 text-muted-foreground md:block" aria-hidden="true" />
      </Menu.Trigger>
      <Menu.Popup label="Workspace" className="w-72">
        <div className="px-2.5 py-2">
          <p className="text-sm font-semibold">Cottage workspace</p>
          <p className="text-xs text-muted-foreground">Local deployment. Sign-in is not configured.</p>
        </div>
        <Menu.Separator />
        <Menu.Label>System status</Menu.Label>
        <div className="px-2.5 pb-2 text-xs" aria-live="polite">
          {health === undefined && <p className="text-muted-foreground">Checking…</p>}
          {health === "unreachable" && (
            <p className="flex items-center gap-1.5 text-error-foreground">
              <CircleX className="size-3.5" aria-hidden="true" /> API unreachable
            </p>
          )}
          {health && health !== "unreachable" && (
            <>
              <p className={cn("flex items-center gap-1.5 font-medium", ok ? "text-success-foreground" : "text-error-foreground")}>
                {ok ? <CircleCheck className="size-3.5" aria-hidden="true" /> : <CircleX className="size-3.5" aria-hidden="true" />}
                {ok ? "All services ready" : "Some services are not ready"}
              </p>
              <ul className="mt-1 grid grid-cols-2 gap-x-3 text-muted-foreground">
                {/* A 503 from a proxy or an error body may arrive without `checks`. */}
                {Object.entries(health.checks ?? {}).map(([k, v]) => (
                  <li key={k} className="flex justify-between gap-2">
                    <span>{humanize(k)}</span>
                    <span className={v === "ok" ? "text-success-foreground" : "text-error-foreground"}>{v}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
        <Menu.Item icon={RefreshCw} closeOnClick={false} onClick={() => setTick((t) => t + 1)}>
          Check status again
        </Menu.Item>
        <Menu.Separator />
        <Menu.LinkItem icon={BookOpen} href="/guide">
          User guide
        </Menu.LinkItem>
        <Menu.LinkItem icon={Code2} href={`${API_BASE_URL}/docs`} external>
          API reference
        </Menu.LinkItem>
      </Menu.Popup>
    </Menu.Root>
  );
}
