import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui/data";
import { VerificationView } from "@/components/views/verification";

export const metadata: Metadata = { title: "Cross-Verification" };

// The view reads URL state on the client, so it renders inside a Suspense boundary.
export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <VerificationView />
    </Suspense>
  );
}
