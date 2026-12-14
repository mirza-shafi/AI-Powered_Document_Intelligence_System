import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui/data";
import { QueueView } from "@/components/views/queue";

export const metadata: Metadata = { title: "Processing queue · Document Intelligence" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <QueueView />
    </Suspense>
  );
}
