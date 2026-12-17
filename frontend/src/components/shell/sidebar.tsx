"use client";

import { Dialog } from "@base-ui/react/dialog";
import { Tooltip } from "@base-ui/react/tooltip";
import { Building2, FileScan, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useId } from "react";

import { cn } from "@/lib/utils";

import { isActive, NAV_SECTIONS, type NavItem } from "./nav-items";
import { DESKTOP_QUERY, useDesktopSidebar, useShell } from "./shell-state";

/*
 * Geometry: the rail is 64px wide and every icon is centred on x = 32px in both states
 * (brand row px-4 + 32px mark; nav px-2 + link px-[15px] + 18px icon; footer px-[23px]).
 * Only the width animates, so icons stay still while labels fade out.
 */

/** Brand mark. No official Cottage logo file exists in the repo, so this is a Lucide icon, not a logo. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-8 shrink-0 items-center justify-center rounded-md bg-button-primary text-button-primary-text",
        className,
      )}
    >
      <FileScan className="size-[18px]" />
    </span>
  );
}

function Brand() {
  return (
    <div className="flex h-16 shrink-0 items-center gap-3 overflow-hidden border-b border-sidebar-border px-4">
      <BrandMark />
      <div className="sidebar-fade min-w-0 leading-tight whitespace-nowrap">
        <p className="truncate text-sm font-semibold text-sidebar-active-text">Cottage</p>
        <p className="truncate text-xs text-sidebar-muted">Document Intelligence</p>
      </div>
    </div>
  );
}

const linkClass =
  "relative flex h-9 w-full items-center gap-3 overflow-hidden rounded-md px-[15px] text-sm font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-sidebar-indicator active:bg-sidebar-active";

function NavLink({
  item,
  active,
  onNavigate,
  tooltip,
}: {
  item: NavItem;
  active: boolean;
  onNavigate?: () => void;
  /** Rail mode: the label is hidden, so it is shown as a tooltip on hover and keyboard focus. */
  tooltip: boolean;
}) {
  const { href, label, icon: Icon } = item;
  const link = (
    <Link
      href={href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        linkClass,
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
      {/* Still the link's accessible name when faded out in the rail. */}
      <span className="sidebar-fade truncate">{label}</span>
    </Link>
  );
  return (
    <Tooltip.Root disabled={!tooltip}>
      <Tooltip.Trigger render={link} />
      <Tooltip.Portal>
        <Tooltip.Positioner side="right" sideOffset={10} className="z-50">
          <Tooltip.Popup className="rounded-md bg-brand-primary px-2 py-1 text-xs font-medium text-button-primary-text shadow-popover transition-opacity duration-150 data-ending-style:opacity-0 data-starting-style:opacity-0">
            {label}
          </Tooltip.Popup>
        </Tooltip.Positioner>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}

function NavSectionGroup({
  label,
  items,
  pathname,
  onNavigate,
  rail,
}: {
  label: string;
  items: NavItem[];
  pathname: string | null;
  onNavigate?: () => void;
  rail: boolean;
}) {
  const id = `nav-${useId().replace(/:/g, "")}`;
  return (
    <div role="group" aria-labelledby={id} className="mb-4 last:mb-0">
      <div className="relative mb-1 flex h-6 items-center px-[15px]">
        <p id={id} className="sidebar-fade text-[11px] font-semibold tracking-wide whitespace-nowrap text-sidebar-muted">
          {label}
        </p>
        <span aria-hidden="true" className="sidebar-divider absolute inset-x-2 top-1/2 h-px bg-sidebar-border" />
      </div>
      <ul className="space-y-0.5">
        {items.map((item) => (
          <li key={item.href}>
            <NavLink item={item} active={isActive(pathname, item.href)} onNavigate={onNavigate} tooltip={rail} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function NavList({
  pathname,
  onNavigate,
  rail = false,
}: {
  pathname: string | null;
  onNavigate?: () => void;
  rail?: boolean;
}) {
  return (
    <nav aria-label="Main" className="flex-1 overflow-x-hidden overflow-y-auto overscroll-contain px-2 py-3">
      {NAV_SECTIONS.map((section) => (
        <NavSectionGroup
          key={section.label}
          label={section.label}
          items={section.items}
          pathname={pathname}
          onNavigate={onNavigate}
          rail={rail}
        />
      ))}
    </nav>
  );
}

function SidebarFooter() {
  return (
    <div className="flex shrink-0 items-center gap-3 overflow-hidden border-t border-sidebar-border px-[23px] py-3 text-xs whitespace-nowrap text-sidebar-muted">
      <Building2 className="size-[18px] shrink-0" aria-hidden="true" />
      <span className="sidebar-fade truncate">Cottage Home Care Services</span>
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

/**
 * Desktop: an in-flow panel whose width animates between 248px and a 64px icon rail; the main
 * column reflows beside it. Every link stays reachable in both states.
 */
export function DesktopSidebar() {
  const [open] = useDesktopSidebar();
  return (
    <aside
      id="app-sidebar"
      aria-label="Sidebar"
      data-state={open ? "expanded" : "collapsed"}
      className="app-sidebar sticky top-0 hidden h-dvh shrink-0 overflow-hidden bg-sidebar lg:block"
    >
      <div className="flex h-full w-full flex-col">
        <Brand />
        <WithPathname>{(pathname) => <NavList pathname={pathname} rail={!open} />}</WithPathname>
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
