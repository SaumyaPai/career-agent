import type { Metadata } from "next";
import { JobsRoute } from "@/components/JobsScreen";

export const metadata: Metadata = { title: "Jobs · Career agent" };

export default function JobsPage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Jobs</h1>
      <JobsRoute />
    </>
  );
}
