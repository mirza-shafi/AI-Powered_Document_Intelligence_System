import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/ui/skeletons";
import { QueueView } from "@/components/views/queue";

export const metadata: Metadata = { title: "Processing Queue" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<ListPageSkeleton label="Loading processing queue" filters={2} cols={6} />}>
      <QueueView />
    </Suspense>
  );
}
