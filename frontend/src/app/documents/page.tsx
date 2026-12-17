import type { Metadata } from "next";
import { Suspense } from "react";

import { ListPageSkeleton } from "@/components/ui/skeletons";
import { DocumentsListView } from "@/components/views/documents-list";

export const metadata: Metadata = { title: "Documents" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<ListPageSkeleton label="Loading documents" filters={4} cols={6} />}>
      <DocumentsListView />
    </Suspense>
  );
}
