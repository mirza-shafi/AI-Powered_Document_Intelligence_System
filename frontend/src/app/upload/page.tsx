import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui/data";
import { UploadView } from "@/components/views/upload";

export const metadata: Metadata = { title: "Upload · Document Intelligence" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <UploadView />
    </Suspense>
  );
}
