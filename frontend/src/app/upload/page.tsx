import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/ui/skeletons";
import { UploadView } from "@/components/views/upload";

export const metadata: Metadata = { title: "Upload Documents" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading upload" />}>
      <UploadView />
    </Suspense>
  );
}
