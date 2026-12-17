import type { Metadata } from "next";
import { Suspense } from "react";

import { PageSkeleton } from "@/components/ui/skeletons";
import { SearchView } from "@/components/views/search";

export const metadata: Metadata = { title: "Search" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<PageSkeleton label="Loading search" />}>
      <SearchView />
    </Suspense>
  );
}
