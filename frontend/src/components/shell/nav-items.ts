import {
  CheckSquare,
  FileText,
  GitCompare,
  History,
  LayoutDashboard,
  ListOrdered,
  Search,
  Upload,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon };

// Document Details is reached from the Documents list (/documents/[id]), so it has no nav entry.
export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/documents", label: "Documents", icon: FileText },
  { href: "/upload", label: "Upload", icon: Upload },
  { href: "/queue", label: "Processing Queue", icon: ListOrdered },
  { href: "/review", label: "Validation & Review", icon: CheckSquare },
  { href: "/verification", label: "Cross-Verification", icon: GitCompare },
  { href: "/search", label: "Search", icon: Search },
  { href: "/history", label: "Processing History", icon: History },
];
