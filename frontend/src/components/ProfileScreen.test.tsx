import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { jsonResponse } from "@/test/fakeSupabase";
import type { Profile } from "@/lib/types";
import { ProfileEditor, ProfileScreen } from "./ProfileScreen";

const PROFILE: Profile = {
  full_name: "Test Person",
  headline: null,
  years_experience: "1.5",
  skills: ["SQL", "Figma"],
  experience: [{ title: "Analyst", company: "Acme", bullets: ["Did things"] }],
  projects: [],
  education: [],
  certifications: [],
  anonymised_summary: "1.5 years. Skills: SQL, Figma.",
};

describe("ProfileScreen (T1.3, T1.10)", () => {
  it("rejects unsupported files without calling the server", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonResponse({ profile: null, resume: null }),
    );
    const user = userEvent.setup({ applyAccept: false });
    render(<ProfileScreen token="tok" />);
    const file = new File(["x"], "photo.png", { type: "image/png" });
    await user.upload(await screen.findByLabelText("Resume file"), file);
    expect(screen.getByRole("alert")).toHaveTextContent("PDF or a Word");
    expect(globalThis.fetch).toHaveBeenCalledTimes(1);
  });

  it("uploads a resume and shows the profile", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonResponse({ profile: null, resume: null }))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            profile: PROFILE,
            resume: { version: 1, source_filename: "cv.pdf", source_type: "pdf", created_at: "" },
            extraction: "rules",
          },
          201,
        ),
      );
    const user = userEvent.setup();
    render(<ProfileScreen token="tok" />);
    await user.upload(
      await screen.findByLabelText("Resume file"),
      new File(["%PDF"], "cv.pdf", { type: "application/pdf" }),
    );
    expect(await screen.findByText("Test Person")).toBeInTheDocument();
    expect(screen.getByText(/basic rules/)).toBeInTheDocument();
    expect(screen.getByText("cv.pdf")).toBeInTheDocument();
    expect(screen.getByText("Did things")).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[1];
    expect(String(url)).toMatch(/\/me\/resume$/);
    expect(init?.body).toBeInstanceOf(FormData);
  });

  it("shows the upload error from the server", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(jsonResponse({ profile: null, resume: null }))
      .mockResolvedValueOnce(jsonResponse({ detail: "This looks like a scanned PDF." }, 400));
    const user = userEvent.setup();
    render(<ProfileScreen token="tok" />);
    await user.upload(
      await screen.findByLabelText("Resume file"),
      new File(["%PDF"], "scan.pdf", { type: "application/pdf" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("scanned PDF");
  });
});

describe("ProfileEditor (T1.10)", () => {
  it("saves edited fields and keeps experience", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(jsonResponse({ profile: { ...PROFILE, skills: ["SQL", "Roadmapping"] } }));
    const onSaved = vi.fn();
    const user = userEvent.setup();
    render(<ProfileEditor token="tok" profile={PROFILE} onSaved={onSaved} />);
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    await user.clear(screen.getByLabelText(/Skills/));
    await user.type(screen.getByLabelText(/Skills/), "SQL, Roadmapping, sql");
    await user.click(screen.getByRole("button", { name: "Save" }));

    const init = fetchMock.mock.calls[0][1]!;
    expect(init.method).toBe("PUT");
    const body = JSON.parse(String(init.body));
    expect(body.skills).toEqual(["SQL", "Roadmapping"]);
    expect(body.years_experience).toBe(1.5);
    expect(body.experience).toEqual(PROFILE.experience);
    expect(onSaved).toHaveBeenCalled();
  });

  it("checks years of experience", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    const user = userEvent.setup();
    render(<ProfileEditor token="tok" profile={PROFILE} onSaved={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Edit profile" }));
    await user.clear(screen.getByLabelText("Years of experience"));
    await user.type(screen.getByLabelText("Years of experience"), "abc");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByRole("alert")).toHaveTextContent("0 to 50");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
