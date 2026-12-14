import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui/data";
import { DocumentsListView } from "@/components/views/documents-list";

export const metadata: Metadata = { title: "Documents · Document Intelligence" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <DocumentsListView />
    </Suspense>
  );
}
