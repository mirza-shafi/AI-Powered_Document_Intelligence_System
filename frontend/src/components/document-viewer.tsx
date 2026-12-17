"use client";

import {
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  Maximize,
  Minimize,
  MoveHorizontal,
  RotateCcw,
  Scan,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { fileUrl } from "@/components/document-actions";
import { buttonVariants } from "@/components/ui/button";
import { Empty, ErrorState, Loading } from "@/components/ui/data";
import { IconButton } from "@/components/ui/overlay";
import { useApi } from "@/hooks/use-api";
import type { DocumentSummary, PageText } from "@/lib/api/client";
import { cn } from "@/lib/utils";

export type Zoom = number | "width" | "page";
const STEPS = [50, 75, 100, 125, 150, 200, 300];
const DEFAULT_ZOOM: Zoom = "width";

type Doc = Pick<DocumentSummary, "id" | "file_type" | "page_count" | "original_filename">;

/**
 * PDF fragment understood by the browsers' built-in viewers (Chromium, Firefox's pdf.js):
 * #page=N plus #zoom=NN, or view=FitH / Fit for the fit modes.
 */
export function pdfFragment(page: number, zoom: Zoom): string {
  if (zoom === "width") return `#page=${page}&view=FitH`;
  if (zoom === "page") return `#page=${page}&view=Fit`;
  return `#page=${page}&zoom=${zoom}`;
}

/**
 * Original-document preview with working page, zoom, fit, full-screen and download controls.
 * Page state is owned by the parent so "go to source page" links elsewhere can drive it.
 */
export function DocumentViewer({
  doc,
  page,
  onPageChange,
  onDownload,
  className,
}: {
  doc: Doc;
  page: number;
  onPageChange: (p: number) => void;
  onDownload: () => void;
  className?: string;
}) {
  const [zoom, setZoom] = useState<Zoom>(DEFAULT_ZOOM);
  const [fullscreen, setFullscreen] = useState(false);
  const frameRef = useRef<HTMLDivElement>(null);
  const pages = Math.max(1, doc.page_count ?? 1);
  const isPdf = doc.file_type === "pdf";
  const isImage = doc.file_type === "jpg" || doc.file_type === "png";
  const visual = isPdf || isImage;
  // TIFF and spreadsheets have no reliable in-browser preview; their extracted text is shown instead.
  const paged = isPdf || !isImage;

  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === frameRef.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  const numeric = typeof zoom === "number" ? zoom : 100;
  const go = (p: number) => onPageChange(Math.min(pages, Math.max(1, p)));
  // From a fit mode, zoom steps start at 100%.
  const zoomBy = (dir: 1 | -1) => {
    const next =
      dir === 1
        ? (STEPS.find((s) => s > numeric) ?? STEPS[STEPS.length - 1])
        : ([...STEPS].reverse().find((s) => s < numeric) ?? STEPS[0]);
    setZoom(next);
  };

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await frameRef.current?.requestFullscreen();
    } catch {
      // Fullscreen can be refused (iframe policy, user setting); the viewer keeps working inline.
    }
  }

  const zoomLabel = zoom === "width" ? "Fit width" : zoom === "page" ? "Fit page" : `${zoom}%`;

  return (
    <div
      ref={frameRef}
      className={cn("flex min-h-0 flex-col overflow-hidden rounded-lg border bg-card", fullscreen && "rounded-none", className)}
    >
      <div role="toolbar" aria-label="Document viewer controls" className="flex flex-wrap items-center gap-1 border-b bg-table-header px-2 py-1.5">
        {paged && (
          <div className="flex items-center gap-1">
            <IconButton size="icon-sm" label="Previous page" disabled={page <= 1} onClick={() => go(page - 1)}>
              <ChevronLeft aria-hidden="true" />
            </IconButton>
            <PageInput page={page} pages={pages} onGo={go} />
            <IconButton size="icon-sm" label="Next page" disabled={page >= pages} onClick={() => go(page + 1)}>
              <ChevronRight aria-hidden="true" />
            </IconButton>
          </div>
        )}
        {visual && (
          <>
            <span className="mx-1 h-5 w-px bg-border" aria-hidden="true" />
            <IconButton size="icon-sm" label="Zoom out" disabled={typeof zoom === "number" && zoom <= STEPS[0]} onClick={() => zoomBy(-1)}>
              <ZoomOut aria-hidden="true" />
            </IconButton>
            <span className="w-16 text-center text-xs tabular-nums text-secondary-foreground" aria-live="polite">
              {zoomLabel}
            </span>
            <IconButton size="icon-sm" label="Zoom in" disabled={typeof zoom === "number" && zoom >= STEPS[STEPS.length - 1]} onClick={() => zoomBy(1)}>
              <ZoomIn aria-hidden="true" />
            </IconButton>
            <IconButton size="icon-sm" label="Fit to width" aria-pressed={zoom === "width"} onClick={() => setZoom("width")}>
              <MoveHorizontal aria-hidden="true" />
            </IconButton>
            <IconButton size="icon-sm" label="Fit to page" aria-pressed={zoom === "page"} onClick={() => setZoom("page")}>
              <Scan aria-hidden="true" />
            </IconButton>
            <IconButton size="icon-sm" label="Reset zoom (100%)" onClick={() => setZoom(100)}>
              <RotateCcw aria-hidden="true" />
            </IconButton>
          </>
        )}
        <div className="ml-auto flex items-center gap-1">
          <IconButton size="icon-sm" label={fullscreen ? "Exit full screen" : "Full screen"} onClick={() => void toggleFullscreen()}>
            {fullscreen ? <Minimize aria-hidden="true" /> : <Maximize aria-hidden="true" />}
          </IconButton>
          <a
            href={fileUrl(doc.id)}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Open original in a new tab"
            title="Open original in a new tab"
            className={buttonVariants({ variant: "ghost", size: "icon-sm" })}
          >
            <ExternalLink aria-hidden="true" />
          </a>
          <IconButton size="icon-sm" label="Download original" onClick={onDownload}>
            <Download aria-hidden="true" />
          </IconButton>
        </div>
      </div>
      <div className="relative min-h-0 flex-1 bg-disabled/40">
        {isPdf && <PdfFrame doc={doc} page={page} zoom={zoom} />}
        {isImage && <ImageFrame doc={doc} zoom={zoom} />}
        {!visual && <TextFallback doc={doc} page={page} />}
      </div>
    </div>
  );
}

function PageInput({ page, pages, onGo }: { page: number; pages: number; onGo: (p: number) => void }) {
  const [draft, setDraft] = useState(String(page));
  const [prev, setPrev] = useState(page);
  if (prev !== page) {
    setPrev(page);
    setDraft(String(page));
  }
  return (
    <form
      className="flex items-center gap-1 text-xs text-secondary-foreground"
      onSubmit={(e) => {
        e.preventDefault();
        const n = Number(draft);
        if (Number.isInteger(n)) onGo(n);
        else setDraft(String(page));
      }}
    >
      <label htmlFor="viewer-page" className="sr-only">
        Page number
      </label>
      <input
        id="viewer-page"
        inputMode="numeric"
        value={draft}
        onChange={(e) => setDraft(e.target.value.replace(/\D/g, ""))}
        onBlur={() => setDraft(String(page))}
        className="h-7 w-10 rounded-md border border-input bg-input-background text-center tabular-nums"
      />
      <span className="whitespace-nowrap">of {pages}</span>
    </form>
  );
}

function PdfFrame({ doc, page, zoom }: { doc: Doc; page: number; zoom: Zoom }) {
  const src = `${fileUrl(doc.id)}${pdfFragment(page, zoom)}`;
  const [loadedSrc, setLoadedSrc] = useState<string>();
  return (
    <>
      {loadedSrc !== src && (
        <div className="absolute inset-0 flex items-center justify-center">
          <Loading label="Loading preview" />
        </div>
      )}
      {/* Keyed by src: viewers read the fragment on load, so a new page or zoom reloads the frame (from cache). */}
      <iframe
        key={src}
        src={src}
        title={`Original document: ${doc.original_filename}, page ${page}`}
        onLoad={() => setLoadedSrc(src)}
        className="relative h-full min-h-[480px] w-full bg-card"
      />
    </>
  );
}

function ImageFrame({ doc, zoom }: { doc: Doc; zoom: Zoom }) {
  const [failed, setFailed] = useState(false);
  if (failed) return <div className="p-4"><ErrorState error={new Error("The original image could not be loaded.")} /></div>;
  return (
    <div className={cn("h-full min-h-[480px] overflow-auto p-4", zoom === "page" && "flex items-center justify-center")}>
      {/* eslint-disable-next-line @next/next/no-img-element -- served by the API with its own headers, not optimisable */}
      <img
        src={fileUrl(doc.id)}
        alt={`Original image: ${doc.original_filename}`}
        onError={() => setFailed(true)}
        className={cn(
          "mx-auto block bg-card shadow-card",
          zoom === "width" && "w-full",
          zoom === "page" && "max-h-full max-w-full object-contain",
        )}
        style={typeof zoom === "number" ? { width: `${zoom}%`, maxWidth: "none" } : undefined}
      />
    </div>
  );
}

function TextFallback({ doc, page }: { doc: Doc; page: number }) {
  const text = useApi<PageText>(`/api/v1/documents/${doc.id}/pages/${page}`);
  const what = doc.file_type === "tiff" ? "TIFF images are not displayed by most browsers" : "Spreadsheets have no visual preview";
  return (
    <div className="flex h-full min-h-[480px] flex-col gap-3 p-4">
      <p className="text-xs text-muted-foreground">
        {what}. Showing the text extracted from {doc.file_type === "tiff" ? "page" : "sheet"} {page}; download the file to see the original.
      </p>
      {text.error && <ErrorState error={text.error} onRetry={text.reload} />}
      {!text.data && !text.error && <Loading />}
      {text.data && (
        <div className="min-h-0 flex-1 overflow-auto rounded-md border bg-card p-3">
          {text.data.sheet_name && <p className="mb-2 text-xs font-semibold">Sheet: {text.data.sheet_name}</p>}
          {text.data.text ? (
            <pre className="font-mono text-xs whitespace-pre-wrap text-secondary-foreground">{text.data.text}</pre>
          ) : (
            <Empty>No text was extracted from this page.</Empty>
          )}
        </div>
      )}
    </div>
  );
}
