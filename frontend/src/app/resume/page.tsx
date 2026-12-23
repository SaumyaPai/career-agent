import type { Metadata } from "next";
import { ResumeRoute } from "@/components/ResumeStudio";

export const metadata: Metadata = { title: "Resume studio · Career agent" };

export default function ResumePage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Resume studio</h1>
      <ResumeRoute />
    </>
  );
}
