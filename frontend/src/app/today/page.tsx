import type { Metadata } from "next";
import { TodayRoute } from "@/components/TodayScreen";

export const metadata: Metadata = { title: "Today · Career agent" };

export default function TodayPage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Today</h1>
      <TodayRoute />
    </>
  );
}
