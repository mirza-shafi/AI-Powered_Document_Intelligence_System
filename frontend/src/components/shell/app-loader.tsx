import { FileScan } from "lucide-react";

/** Milliseconds after which a loader that is still showing switches to the error state. */
export const LOADER_TIMEOUT_MS = 15000;

/**
 * Inline script for the root layout. A fixed string, no user input. If the app has not hydrated
 * after LOADER_TIMEOUT_MS (a script chunk failed to load, the server went away), the loader stops
 * spinning and offers a reload instead of spinning forever.
 */
export const LOADER_TIMEOUT_SCRIPT = `setTimeout(function(){var d=document.documentElement;if(!d.hasAttribute("data-ready"))d.setAttribute("data-loader-failed","")},${LOADER_TIMEOUT_MS})`;

/**
 * Branded first-load screen. Server-rendered and hidden by CSS: it only appears if the app is
 * still starting after 400ms, and fades out as soon as the shell hydrates (html[data-ready]).
 * It never shows on in-app navigation because the layout, and this element, stay mounted.
 * No official Cottage logo file exists in the repo, so the mark is a Lucide icon.
 */
export function AppLoader() {
  return (
    <div id="app-loader" className="app-loader fixed inset-0 z-[80] flex items-center justify-center bg-background p-6">
      <div className="flex flex-col items-center gap-4 text-center">
        <span
          aria-hidden="true"
          className="flex size-12 items-center justify-center rounded-lg bg-brand-primary text-button-primary-text"
        >
          <FileScan className="size-6" />
        </span>
        <p className="text-base font-semibold text-foreground">Cottage Document Intelligence</p>
        <div role="status" className="app-loader-busy flex items-center gap-2.5 text-sm text-muted-foreground">
          <span
            aria-hidden="true"
            className="size-4 rounded-full border-2 border-skeleton border-t-button-primary motion-safe:animate-spin"
          />
          Loading workspace…
        </div>
        <div role="alert" className="app-loader-failed max-w-sm flex-col items-center gap-3 text-sm text-secondary-foreground">
          <p>The workspace did not finish loading. Check that the application is running, then reload the page.</p>
          {/* An empty href reloads the current URL without needing JavaScript, which may be what failed. */}
          <a
            href=""
            className="inline-flex h-[38px] items-center rounded-md bg-button-primary px-3.5 text-[13px] font-medium text-button-primary-text hover:bg-button-primary-hover"
          >
            Reload
          </a>
        </div>
      </div>
    </div>
  );
}
