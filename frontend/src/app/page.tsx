import type { Metadata } from "next";
import { Suspense } from "react";

import { DashboardSkeleton } from "@/components/ui/skeletons";
import { DashboardView } from "@/components/views/dashboard";

// The root page shares the root layout's segment, where the title template does not apply.
export const metadata: Metadata = { title: { absolute: "Overview | Cottage Document Intelligence" } };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<DashboardSkeleton />}>
      <DashboardView />
    </Suspense>
  );
}
