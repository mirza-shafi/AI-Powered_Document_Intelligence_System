"use client";

import { Dialog } from "@base-ui/react/dialog";
import { X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect } from "react";

import { cn } from "@/lib/utils";

import { isActive, NAV_SECTIONS } from "./nav-items";
import { DESKTOP_QUERY, useDesktopSidebar, useShell } from "./shell-state";

function Brand() {
  // No official logo asset exists in the repo, so the identity is text only.
  return (
    <div className="flex h-16 shrink-0 items-center gap-3 border-b border-sidebar-border px-5">
      <span
        aria-hidden="true"
        className="flex size-8 shrink-0 items-center justify-center rounded-md border border-sidebar-border text-[13px] font-semibold text-sidebar-active-text"
      >
        C
      </span>
      <div className="min-w-0 leading-tight">
        <p className="truncate text-sm font-semibold text-sidebar-active-text">Cottage</p>
        <p className="truncate text-xs text-sidebar-muted">Document Intelligence</p>
      </div>
    </div>
  );
}

function NavList({ pathname, onNavigate }: { pathname: string | null; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex-1 overflow-x-hidden overflow-y-auto overscroll-contain px-3 py-4">
      {NAV_SECTIONS.map((section) => (
        <div key={section.label} className="mb-5 last:mb-0">
          <p className="mb-1.5 px-3 text-[11px] font-semibold tracking-wide whitespace-nowrap text-sidebar-muted">
            {section.label}
          </p>
          <ul className="space-y-0.5">
            {section.items.map(({ href, label, icon: Icon }) => {
              const active = isActive(pathname, href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "relative flex h-9 items-center gap-3 rounded-md px-3 text-sm font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-sidebar-indicator active:bg-sidebar-active",
                      active
                        ? "bg-sidebar-active text-sidebar-active-text"
                        : "text-sidebar-text hover:bg-sidebar-hover hover:text-sidebar-active-text",
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className={cn(
                        "absolute top-1.5 bottom-1.5 left-0 w-[3px] rounded-r bg-sidebar-indicator transition-opacity duration-150",
                        active ? "opacity-100" : "opacity-0",
                      )}
                    />
                    <Icon className="size-[18px] shrink-0" aria-hidden="true" />
                    <span className="truncate">{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function SidebarFooter() {
  return (
    <div className="shrink-0 border-t border-sidebar-border px-5 py-3 text-xs whitespace-nowrap text-sidebar-muted">
      Cottage Home Care Services
    </div>
  );
}

function PathAware({ children }: { children: (pathname: string | null) => React.ReactNode }) {
  return <>{children(usePathname())}</>;
}

/** The pathname is runtime data under Cache Components, so the active highlight streams in. */
function WithPathname({ children }: { children: (pathname: string | null) => React.ReactNode }) {
  return (
    <Suspense fallback={children(null)}>
      <PathAware>{children}</PathAware>
    </Suspense>
  );
}

/** Desktop: an in-flow panel whose width animates 248px to 0; the main column reflows beside it. */
export function DesktopSidebar() {
  const [open] = useDesktopSidebar();
  return (
    <aside
      id="app-sidebar"
      aria-label="Sidebar"
      inert={!open}
      className="app-sidebar sticky top-0 hidden h-dvh shrink-0 overflow-hidden bg-sidebar lg:block"
    >
      {/* Fixed-width inner column: text never wraps or squashes while the width animates. */}
      <div className="flex h-full w-[248px] flex-col">
        <Brand />
        <WithPathname>{(pathname) => <NavList pathname={pathname} />}</WithPathname>
        <SidebarFooter />
      </div>
    </aside>
  );
}

/** Mobile and tablet: a modal drawer (focus trap, Escape, backdrop click and scroll lock from Base UI). */
export function MobileSidebar() {
  const { mobileOpen, setMobileOpen } = useShell();

  // Close if the viewport grows to desktop while the drawer is open.
  useEffect(() => {
    if (!mobileOpen) return;
    const mq = window.matchMedia(DESKTOP_QUERY);
    const onChange = () => mq.matches && setMobileOpen(false);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [mobileOpen, setMobileOpen]);

  return (
    <Dialog.Root open={mobileOpen} onOpenChange={setMobileOpen}>
      <Dialog.Portal>
        <Dialog.Backdrop className="fixed inset-0 z-40 bg-brand-primary/50 transition-opacity duration-[280ms] data-ending-style:opacity-0 data-starting-style:opacity-0 lg:hidden" />
        <Dialog.Popup
          aria-label="Navigation"
          className="fixed inset-y-0 left-0 z-50 flex w-[min(248px,85vw)] flex-col bg-sidebar shadow-popover outline-none transition-transform duration-[280ms] ease-[var(--ease-sidebar)] data-ending-style:-translate-x-full data-starting-style:-translate-x-full lg:hidden"
        >
          <Dialog.Title className="sr-only">Navigation</Dialog.Title>
          <div className="relative">
            <Brand />
            <Dialog.Close
              aria-label="Close navigation"
              className="absolute top-1/2 right-3 flex size-8 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-sidebar-text hover:bg-sidebar-hover hover:text-sidebar-active-text"
            >
              <X className="size-[18px]" aria-hidden="true" />
            </Dialog.Close>
          </div>
          <WithPathname>
            {(pathname) => <NavList pathname={pathname} onNavigate={() => setMobileOpen(false)} />}
          </WithPathname>
          <SidebarFooter />
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
