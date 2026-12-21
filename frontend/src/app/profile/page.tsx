import type { Metadata } from "next";
import { ProfileRoute } from "@/components/ProfileScreen";

export const metadata: Metadata = { title: "Profile · Career agent" };

export default function ProfilePage() {
  return (
    <>
      <h1 className="mb-6 text-3xl font-semibold">Your profile</h1>
      <ProfileRoute />
    </>
  );
}
