import { ListPageSkeleton } from "@/components/ui/skeletons";

// Shown in the main area during navigation; the sidebar and navbar stay mounted.
export default function Loading() {
  return <ListPageSkeleton label="Loading processing history" filters={3} cols={5} />;
}
