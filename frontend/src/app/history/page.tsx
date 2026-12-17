import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/ui/skeletons";
import { HistoryView } from "@/components/views/history";

export const metadata: Metadata = { title: "Processing History" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<ListPageSkeleton label="Loading processing history" filters={3} cols={5} />}>
      <HistoryView />
    </Suspense>
  );
}
