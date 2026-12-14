"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";

import { cn } from "@/lib/utils";

import { NAV_ITEMS } from "./nav-items";

function isActive(pathname: string | null, href: string): boolean {
  if (pathname === null) return false;
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

function SidebarNav({ pathname }: { pathname: string | null }) {
  return (
    <nav
      aria-label="Main"
      className="flex shrink-0 gap-1 overflow-x-auto border-b bg-sidebar p-2 md:w-56 md:flex-col md:overflow-visible md:border-r md:border-b-0"
    >
      {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
        const active = isActive(pathname, href);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 whitespace-nowrap rounded-md px-2.5 py-1.5 text-sm text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
              active && "bg-sidebar-accent font-medium text-sidebar-primary",
            )}
          >
            <Icon className="size-4 shrink-0" aria-hidden="true" />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

function SidebarWithActiveRoute() {
  return <SidebarNav pathname={usePathname()} />;
}

/** The pathname is runtime data, so the active highlight streams in; the static nav renders first. */
export function Sidebar() {
  return (
    <Suspense fallback={<SidebarNav pathname={null} />}>
      <SidebarWithActiveRoute />
    </Suspense>
  );
}
