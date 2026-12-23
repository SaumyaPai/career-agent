import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { OcrProgress } from "@/lib/ocr";
import type { ScoreResult } from "@/lib/studio";
import { ScorePanel, ScreenshotReader } from "./ScorePanel";

const RESULT: ScoreResult = {
  score: 72,
  categories: [
    { id: "keywords", label: "Keywords", score: 60 },
    { id: "content", label: "Bullet quality", score: 80 },
  ],
  checks: [
    {
      id: "email",
      category: "sections",
      status: "pass",
      title: "Email address",
      detail: "",
      fix: "",
      items: [],
    },
    {
      id: "numbers",
      category: "content",
      status: "fail",
      title: "Bullets show results with numbers",
      detail: "1 of 4 have a number.",
      fix: "Add a number to show impact.",
      items: ["Wrote PRDs for the team"],
    },
  ],
  keywords: { source: "job", found: [{ keyword: "SQL", count: 3 }], missing: ["Jira"] },
  file_checks: [
    {
      id: "two_column",
      category: "file",
      status: "fail",
      title: "Single column",
      detail: "",
      fix: "Use one column.",
      items: [],
    },
  ],
};

describe("ScorePanel", () => {
  it("shows score, problems first with fixes, keywords and file checks", async () => {
    const user = userEvent.setup();
    const onScore = vi.fn();
    const onAddSkill = vi.fn();
    render(
      <ScorePanel
        result={RESULT}
        jobDescription=""
        onScore={onScore}
        onAddSkill={onAddSkill}
        busy={false}
        error={null}
      />,
    );
    expect(screen.getByTestId("ats-score")).toHaveTextContent("72");
    expect(screen.getByText("Add a number to show impact.")).toBeInTheDocument();
    expect(screen.getByText("Wrote PRDs for the team")).toBeInTheDocument();
    expect(screen.getByText("1 check passed")).toBeInTheDocument();
    expect(
      within(screen.getByRole("list", { name: "Keywords found" })).getByText(/SQL/),
    ).toHaveTextContent("×3");
    expect(screen.getByText("Use one column.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Add Jira to skills" }));
    expect(onAddSkill).toHaveBeenCalledWith("Jira");
    await user.type(screen.getByLabelText(/Job description/), "Need SQL");
    await user.click(screen.getByRole("button", { name: "Check again" }));
    expect(onScore).toHaveBeenCalledWith("Need SQL");
  });

  it("explains when there are no keywords to compare", () => {
    render(
      <ScorePanel
        result={{
          ...RESULT,
          keywords: { source: "none", found: [], missing: [] },
          file_checks: [],
        }}
        jobDescription=""
        onScore={vi.fn()}
        onAddSkill={vi.fn()}
        busy={false}
        error={null}
      />,
    );
    expect(screen.getByText(/Add a job track or paste a job description/)).toBeInTheDocument();
    expect(screen.queryByText("Your uploaded file")).not.toBeInTheDocument();
  });
});

describe("ScreenshotReader (T2.9: job description from screenshots)", () => {
  const png = (name: string) => new File(["x"], name, { type: "image/png" });

  it("reads screenshots on the device and adds the text to the job box", async () => {
    const user = userEvent.setup();
    const read = vi.fn(async (_files: File[], onProgress?: (p: OcrProgress) => void) => {
      onProgress?.({ image: 1, of: 2, percent: 50, stage: "Reading" });
      return "Product Manager. Need SQL, A/B testing and Jira. 0-2 years.";
    });
    render(
      <ScorePanel
        result={null}
        jobDescription=""
        onScore={vi.fn()}
        onAddSkill={vi.fn()}
        busy={false}
        error={null}
        readImages={read}
      />,
    );
    await user.upload(screen.getByTestId("jd-screenshots"), [png("a.png"), png("b.png")]);
    expect(read.mock.calls[0][0]).toHaveLength(2);
    expect(await screen.findByText(/Text added below/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Job description/)).toHaveValue(
      "Product Manager. Need SQL, A/B testing and Jira. 0-2 years.",
    );
  });

  it("says so when there's too little text, and on failure", async () => {
    const user = userEvent.setup();
    const onText = vi.fn();
    const { unmount } = render(
      <ScreenshotReader onText={onText} read={vi.fn().mockResolvedValue("Apply")} />,
    );
    await user.upload(screen.getByTestId("jd-screenshots"), png("a.png"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't find much text");
    expect(onText).not.toHaveBeenCalled();
    unmount();

    render(<ScreenshotReader onText={onText} read={vi.fn().mockRejectedValue(new Error("x"))} />);
    await user.upload(screen.getByTestId("jd-screenshots"), png("a.png"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't read the screenshots");
  });
});
