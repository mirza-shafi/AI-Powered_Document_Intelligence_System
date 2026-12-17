import {
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  Copy,
  GitCompare,
  Info,
  Loader2,
  MinusCircle,
  XCircle,
  type LucideIcon,
} from "lucide-react";

import { cn } from "@/lib/utils";

export type Tone = "neutral" | "info" | "success" | "warning" | "danger";

const TONES: Record<Tone, string> = {
  neutral: "border-border bg-table-header text-secondary-foreground",
  info: "border-info/25 bg-info-background text-info-foreground",
  success: "border-success/25 bg-success-background text-success-foreground",
  warning: "border-warning/30 bg-warning-background text-warning-foreground",
  danger: "border-error/25 bg-error-background text-error-foreground",
};

/** Color is never the only signal: every badge has an icon and a text label. */
export function Badge({
  tone = "neutral",
  icon: Icon,
  spin,
  children,
  className,
}: {
  tone?: Tone;
  icon?: LucideIcon;
  spin?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-xs leading-4 font-medium whitespace-nowrap",
        TONES[tone],
        className,
      )}
    >
      {Icon && <Icon className={cn("size-3.5 shrink-0", spin && "motion-safe:animate-spin")} aria-hidden="true" />}
      {children}
    </span>
  );
}

export const STATUS_META: Record<string, { tone: Tone; icon: LucideIcon; label: string; spin?: boolean }> = {
  queued: { tone: "neutral", icon: CircleDashed, label: "Queued" },
  processing: { tone: "info", icon: Loader2, label: "Processing", spin: true },
  completed: { tone: "success", icon: CheckCircle2, label: "Completed" },
  requires_review: { tone: "warning", icon: AlertTriangle, label: "Needs review" },
  failed: { tone: "danger", icon: XCircle, label: "Failed" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS_META[status] ?? { tone: "neutral" as Tone, icon: Info, label: status };
  return (
    <Badge tone={s.tone} icon={s.icon} spin={s.spin}>
      {s.label}
    </Badge>
  );
}

export const SEVERITY_META: Record<string, { tone: Tone; icon: LucideIcon; label: string }> = {
  error: { tone: "danger", icon: XCircle, label: "Error" },
  warning: { tone: "warning", icon: AlertTriangle, label: "Warning" },
  info: { tone: "neutral", icon: Info, label: "Info" },
};

export function SeverityBadge({ severity }: { severity: string }) {
  const s = SEVERITY_META[severity] ?? SEVERITY_META.info;
  return (
    <Badge tone={s.tone} icon={s.icon}>
      {s.label}
    </Badge>
  );
}

const OUTCOME: Record<string, { tone: Tone; icon: LucideIcon; label: string }> = {
  matched: { tone: "success", icon: CheckCircle2, label: "Matched" },
  needs_review: { tone: "warning", icon: AlertTriangle, label: "Needs review" },
  unmatched_left: { tone: "danger", icon: MinusCircle, label: "Only in left" },
  unmatched_right: { tone: "danger", icon: MinusCircle, label: "Only in right" },
  duplicate_left: { tone: "warning", icon: Copy, label: "Duplicate (left)" },
  duplicate_right: { tone: "warning", icon: Copy, label: "Duplicate (right)" },
};

export function OutcomeBadge({ outcome }: { outcome: string }) {
  const o = OUTCOME[outcome] ?? { tone: "neutral" as Tone, icon: GitCompare, label: outcome };
  return (
    <Badge tone={o.tone} icon={o.icon}>
      {o.label}
    </Badge>
  );
}

export const OUTCOME_LABELS = Object.fromEntries(Object.entries(OUTCOME).map(([k, v]) => [k, v.label]));
