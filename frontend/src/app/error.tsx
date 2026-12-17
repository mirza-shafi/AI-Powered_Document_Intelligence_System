"use client";

import { AlertCircle, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";

/**
 * Route error boundary: a page that throws while rendering shows this in the main area,
 * with the shell still usable, instead of a blank screen. No stack trace or internals are shown.
 */
export default function RouteError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div role="alert" className="mx-auto mt-10 flex max-w-md flex-col items-center gap-3 rounded-lg border bg-card p-6 text-center">
      <span className="flex size-10 items-center justify-center rounded-full bg-error-background text-error">
        <AlertCircle className="size-5" aria-hidden="true" />
      </span>
      <h1 className="text-base font-semibold">This page could not be displayed</h1>
      <p className="text-sm text-muted-foreground">Something went wrong while showing this page. Try again, or use the sidebar to go elsewhere.</p>
      <Button variant="primary" onClick={reset}>
        <RefreshCw aria-hidden="true" /> Try again
      </Button>
    </div>
  );
}
