import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui/data";
import { DocumentDetailView } from "@/components/views/document-detail";

export const metadata: Metadata = { title: "Document details · Document Intelligence" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DocumentDetailView />
    </Suspense>
  );
}
