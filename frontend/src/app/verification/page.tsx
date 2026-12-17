import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/ui/skeletons";
import { VerificationView } from "@/components/views/verification";

export const metadata: Metadata = { title: "Cross-Verification" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading cross-verification" panels={2} />}>
      <VerificationView />
    </Suspense>
  );
}
