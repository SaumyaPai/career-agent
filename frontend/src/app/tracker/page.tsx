import type { Metadata } from "next";
import { TrackerRoute } from "@/components/TrackerScreen";

export const metadata: Metadata = { title: "Tracker · Career agent" };

export default function TrackerPage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Tracker</h1>
      <TrackerRoute />
    </>
  );
}
