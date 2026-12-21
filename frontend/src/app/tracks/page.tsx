import type { Metadata } from "next";
import { TracksRoute } from "@/components/TracksScreen";

export const metadata: Metadata = { title: "Job tracks · Career agent" };

export default function TracksPage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Job tracks</h1>
      <TracksRoute />
    </>
  );
}
