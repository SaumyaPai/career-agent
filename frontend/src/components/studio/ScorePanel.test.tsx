import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ScoreResult } from "@/lib/studio";
import { ScorePanel } from "./ScorePanel";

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
