import type { Metadata } from "next";
import { Suspense } from "react";

import { ReviewSkeleton } from "@/components/ui/skeletons";
import { ReviewView } from "@/components/views/review";

export const metadata: Metadata = { title: "Validation & Review" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<ReviewSkeleton />}>
      <ReviewView />
    </Suspense>
  );
}
