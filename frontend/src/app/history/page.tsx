import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui/data";
import { HistoryView } from "@/components/views/history";

export const metadata: Metadata = { title: "Processing history · Document Intelligence" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <HistoryView />
    </Suspense>
  );
}
