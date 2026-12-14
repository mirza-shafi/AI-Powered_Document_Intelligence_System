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

type Tone = "neutral" | "info" | "success" | "warning" | "danger";

const TONES: Record<Tone, string> = {
  neutral: "border-border bg-muted text-foreground/80",
  info: "border-blue-200 bg-blue-50 text-blue-800",
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  warning: "border-amber-200 bg-amber-50 text-amber-900",
  danger: "border-red-200 bg-red-50 text-red-800",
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
        "inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-0.5 text-xs font-medium",
        TONES[tone],
        className,
      )}
    >
      {Icon && <Icon className={cn("size-3.5 shrink-0", spin && "motion-safe:animate-spin")} aria-hidden="true" />}
      {children}
    </span>
  );
}

const STATUS: Record<string, { tone: Tone; icon: LucideIcon; label: string; spin?: boolean }> = {
  queued: { tone: "neutral", icon: CircleDashed, label: "Queued" },
  processing: { tone: "info", icon: Loader2, label: "Processing", spin: true },
  completed: { tone: "success", icon: CheckCircle2, label: "Completed" },
  requires_review: { tone: "warning", icon: AlertTriangle, label: "Needs review" },
  failed: { tone: "danger", icon: XCircle, label: "Failed" },
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? { tone: "neutral" as Tone, icon: Info, label: status };
  return (
    <Badge tone={s.tone} icon={s.icon} spin={s.spin}>
      {s.label}
    </Badge>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  if (severity === "error")
    return (
      <Badge tone="danger" icon={XCircle}>
        Error
      </Badge>
    );
  if (severity === "warning")
    return (
      <Badge tone="warning" icon={AlertTriangle}>
        Warning
      </Badge>
    );
  return (
    <Badge tone="neutral" icon={Info}>
      Info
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
