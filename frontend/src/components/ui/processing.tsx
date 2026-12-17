import { Progress } from "@/components/ui/data";
import type { JobListItem } from "@/lib/api/client";
import { formatStage } from "@/lib/format";
import { cn } from "@/lib/utils";

type JobLike = Pick<JobListItem, "status" | "stage" | "progress_pct" | "document_filename">;

/**
 * The job's own persisted percentage and stage, exactly as the worker reported them. A queued job
 * has not started, so it says so instead of animating; finished jobs show where they ended.
 */
export function JobProgress({ job, showValue }: { job: JobLike; showValue?: boolean }) {
  const label = `Progress for ${job.document_filename}`;
  if (job.status === "queued") return <span className="text-xs whitespace-nowrap text-muted-foreground">Waiting in queue</span>;
  return (
    <div className="flex items-center gap-2">
      <Progress value={job.progress_pct} label={label} />
      {showValue && <span className="w-9 shrink-0 text-right text-xs text-secondary-foreground tabular-nums">{job.progress_pct}%</span>}
    </div>
  );
}

/**
 * Compact processing status for tables: the current backend stage, plus the real percentage while
 * the job runs. Failed jobs name the stage they stopped in (the worker keeps it on failure).
 */
export function ProcessingIndicator({ job, className }: { job: JobLike; className?: string }) {
  const running = job.status === "processing";
  let text: string;
  if (job.status === "queued") text = "Waiting in queue";
  else if (running) text = formatStage(job.stage);
  else if (job.status === "failed") text = job.stage && job.stage !== "done" ? `Stopped at ${formatStage(job.stage).toLowerCase()}` : "Stopped";
  else text = "Finished";
  return (
    <div className={cn("min-w-28", className)}>
      {running && (
        <div className="mb-1 flex items-center gap-2">
          <Progress value={job.progress_pct} label={`Progress for ${job.document_filename}`} />
          <span className="w-8 shrink-0 text-right text-xs text-secondary-foreground tabular-nums">{job.progress_pct}%</span>
        </div>
      )}
      <p className="truncate text-xs text-muted-foreground" title={text}>
        {text}
      </p>
    </div>
  );
}
