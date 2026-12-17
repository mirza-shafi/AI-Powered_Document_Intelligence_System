"use client";

import { ArrowLeft, ChevronRight, Menu, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense } from "react";

import { IconButton } from "@/components/ui/overlay";

import { backFallback, crumbsFor } from "./nav-items";
import { Notifications } from "./notifications";
import { useDesktopSidebar, useLastUrl, useShell } from "./shell-state";
import { WorkspaceMenu } from "./workspace-menu";

/**
 * Two buttons, one per layout, so each has an accurate name and state: on desktop it switches
 * the sidebar between expanded and the icon rail; below 1024px it opens the navigation drawer.
 */
function SidebarToggle() {
  const [desktopOpen, setDesktopOpen] = useDesktopSidebar();
  const { mobileOpen, setMobileOpen } = useShell();
  return (
    <>
      <IconButton
        label={desktopOpen ? "Collapse sidebar" : "Expand sidebar"}
        aria-controls="app-sidebar"
        aria-expanded={desktopOpen}
        className="hidden lg:inline-flex"
        onClick={() => setDesktopOpen(!desktopOpen)}
      >
        {desktopOpen ? (
          <PanelLeftClose className="size-5" aria-hidden="true" />
        ) : (
          <PanelLeftOpen className="size-5" aria-hidden="true" />
        )}
      </IconButton>
      <IconButton
        label="Open navigation"
        aria-expanded={mobileOpen}
        aria-haspopup="dialog"
        className="lg:hidden"
        onClick={() => setMobileOpen(true)}
      >
        <Menu className="size-5" aria-hidden="true" />
      </IconButton>
    </>
  );
}

function BackButton({ pathname }: { pathname: string }) {
  const router = useRouter();
  const { history } = useShell();
  const fallbackPath = backFallback(pathname);
  const fallbackUrl = useLastUrl(fallbackPath ?? "/");
  if (!fallbackPath) return null;
  const prev = history.length >= 2 ? history[history.length - 2] : undefined;
  return (
    <IconButton
      label="Back"
      onClick={() => {
        // Browser back when we know the previous entry is in this app (keeps its filters and scroll);
        // otherwise go to the parent list, using its last-seen filters.
        if (prev && prev.pathname !== pathname) router.back();
        else router.push(fallbackUrl);
      }}
    >
      <ArrowLeft className="size-5" aria-hidden="true" />
    </IconButton>
  );
}

function Breadcrumbs({ pathname }: { pathname: string }) {
  const { detailLabel } = useShell();
  const documentsUrl = useLastUrl("/documents");
  const crumbs = crumbsFor(pathname, detailLabel);
  return (
    <nav aria-label="Breadcrumb" className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1.5 text-[13px]">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          // Crumbs back to the list restore its last filters and page.
          const href = c.href === "/documents" && !last ? documentsUrl : c.href;
          return (
            <li key={`${c.label}-${i}`} className={last ? "flex min-w-0 items-center gap-1.5" : "hidden shrink-0 items-center gap-1.5 sm:flex"}>
              {last ? (
                <span aria-current="page" className="truncate font-semibold text-foreground" title={c.label}>
                  {c.label}
                </span>
              ) : href ? (
                <Link href={href} className="text-muted-foreground hover:text-foreground hover:underline">
                  {c.label}
                </Link>
              ) : (
                <span className="text-muted-foreground">{c.label}</span>
              )}
              {!last && <ChevronRight className="size-3.5 text-muted-foreground" aria-hidden="true" />}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function PathParts() {
  const pathname = usePathname();
  return (
    <>
      <BackButton pathname={pathname} />
      <Breadcrumbs pathname={pathname} />
    </>
  );
}

export function Navbar() {
  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center gap-2 border-b bg-navbar px-3 sm:px-4 lg:px-6">
      <SidebarToggle />
      <div className="flex min-w-0 flex-1 items-center gap-1">
        <Suspense fallback={null}>
          <PathParts />
        </Suspense>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        <Notifications />
        <span className="mx-1 hidden h-6 w-px bg-border sm:block" aria-hidden="true" />
        <WorkspaceMenu />
      </div>
    </header>
  );
}
