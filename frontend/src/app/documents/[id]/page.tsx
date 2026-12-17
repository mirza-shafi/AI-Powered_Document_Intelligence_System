import type { Metadata } from "next";
import { Suspense } from "react";

import { DocumentDetailSkeleton } from "@/components/ui/skeletons";
import { DocumentDetailView } from "@/components/views/document-detail";

export const metadata: Metadata = { title: "Document details" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<DocumentDetailSkeleton />}>
      <DocumentDetailView />
    </Suspense>
  );
}
