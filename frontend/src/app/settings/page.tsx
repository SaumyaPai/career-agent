import type { Metadata } from "next";
import { SettingsRoute } from "@/components/SettingsScreen";

export const metadata: Metadata = { title: "Settings · Career agent" };

export default function SettingsPage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Settings</h1>
      <SettingsRoute />
    </>
  );
}
