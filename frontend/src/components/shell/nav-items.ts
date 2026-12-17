import {
  FileText,
  GitCompare,
  History,
  LayoutDashboard,
  ListChecks,
  ListOrdered,
  Search,
  Upload,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };
export type NavSection = { label: string; items: NavItem[] };

// Document Details (/documents/[id]) is reached from lists, so it is not in the sidebar.
export const NAV_SECTIONS: NavSection[] = [
  {
    label: "Workspace",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard },
      { href: "/documents", label: "Documents", icon: FileText },
      { href: "/upload", label: "Upload Documents", icon: Upload },
      { href: "/queue", label: "Processing Queue", icon: ListOrdered },
    ],
  },
  {
    label: "Quality Control",
    items: [
      { href: "/review", label: "Validation & Review", icon: ListChecks },
      { href: "/verification", label: "Cross-Verification", icon: GitCompare },
    ],
  },
  {
    label: "Data & Activity",
    items: [
      { href: "/search", label: "Search", icon: Search },
      { href: "/history", label: "Processing History", icon: History },
    ],
  },
];

export const NAV_ITEMS: NavItem[] = NAV_SECTIONS.flatMap((s) => s.items);

export function isActive(pathname: string | null, href: string): boolean {
  if (pathname === null) return false;
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export type Crumb = { label: string; href?: string };

/**
 * Breadcrumb trail for a path. Section names are plain text (they are groupings, not pages);
 * every other crumb links to a real route. `detailLabel` names a dynamic page, e.g. a file name.
 */
export function crumbsFor(pathname: string, detailLabel?: string): Crumb[] {
  if (pathname === "/guide") return [{ label: "Help" }, { label: "User Guide", href: "/guide" }];
  if (/^\/documents\/[^/]+$/.test(pathname)) {
    return [
      { label: "Workspace" },
      { label: "Documents", href: "/documents" },
      { label: detailLabel || "Document details", href: pathname },
    ];
  }
  for (const section of NAV_SECTIONS) {
    const item = section.items.find((i) => i.href === pathname);
    if (item) return [{ label: section.label }, { label: item.label, href: item.href }];
  }
  return [{ label: "Workspace" }];
}

/** Pages that are a level below a list get a Back button; top-level pages do not. */
export function backFallback(pathname: string): string | null {
  if (/^\/documents\/[^/]+$/.test(pathname)) return "/documents";
  return null;
}


/** localStorage key for the desktop sidebar preference (read by an inline script in the root layout). */
export const SIDEBAR_KEY = "cdi.sidebar";
