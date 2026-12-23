import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { emptyContent, type ResumeContent, type Rewrite } from "@/lib/studio";
import { AddProjectForm, Bullets, Editor, type Improve } from "./Editor";

function BulletsHarness({ improve, start }: { improve: Improve; start: string[] }) {
  const [b, setB] = useState(start);
  return (
    <>
      <Bullets owner="Analyst" bullets={b} onChange={setB} improve={improve} />
      <output data-testid="value">{JSON.stringify(b)}</output>
    </>
  );
}

const value = () => JSON.parse(screen.getByTestId("value").textContent!);

describe("Bullets: AI suggestions you accept or reject (T2.4 in the UI)", () => {
  it("uses a suggestion, keeps another, and shows why one was skipped", async () => {
    const user = userEvent.setup();
    const improve = vi.fn(
      async (bullets: string[]): Promise<Rewrite[]> => [
        {
          key: "b0",
          original: bullets[0],
          suggestion: "Built 3 dashboards for sales.",
          reason: "Clearer",
        },
        { key: "b1", original: bullets[1], suggestion: "Led weekly reviews.", reason: "" },
        {
          key: "b2",
          original: bullets[2],
          suggestion: null,
          reason: "Skipped: the suggestion added details that aren't in your bullet (Tableau).",
        },
      ],
    );
    render(
      <BulletsHarness
        improve={improve}
        start={["made 3 dashboards", "weekly reviews", "charts"]}
      />,
    );
    await user.click(screen.getByRole("button", { name: /Suggest better wording/ }));
    expect(improve).toHaveBeenCalledWith(["made 3 dashboards", "weekly reviews", "charts"]);
    expect(await screen.findByText(/added details that aren't in your bullet/)).toBeInTheDocument();

    const use = screen.getAllByRole("button", { name: "Use this" });
    await user.click(use[0]);
    await user.click(screen.getByRole("button", { name: "Keep mine" }));
    expect(value()).toEqual(["Built 3 dashboards for sales.", "weekly reviews", "charts"]);
    expect(screen.queryByRole("button", { name: "Use this" })).not.toBeInTheDocument();
  });

  it("shows the server's error, e.g. AI not set up", async () => {
    const user = userEvent.setup();
    const improve = vi.fn().mockRejectedValue(new Error("AI rewrites need the Groq key"));
    render(<BulletsHarness improve={improve} start={["made dashboards"]} />);
    await user.click(screen.getByRole("button", { name: /Suggest better wording/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Groq");
  });

  it("adds and removes bullets", async () => {
    const user = userEvent.setup();
    render(<BulletsHarness improve={vi.fn()} start={["one"]} />);
    await user.click(screen.getByRole("button", { name: "+ Add bullet" }));
    await user.type(screen.getByLabelText("Analyst: bullet 2"), "two");
    await user.click(screen.getByRole("button", { name: "Remove Analyst bullet 1" }));
    expect(value()).toEqual(["two"]);
  });
});

describe("AddProjectForm (T2.7: add a project with the guided form)", () => {
  it("builds bullets from plain answers", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(<AddProjectForm onAdd={onAdd} onCancel={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Add project" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Give the project a name");

    await user.type(screen.getByLabelText("Project name"), "Invoice Bot");
    await user.type(screen.getByLabelText("What did you build?"), "a bot that checks invoices");
    await user.type(screen.getByLabelText(/Tools used/), "Python, Zapier");
    await user.type(screen.getByLabelText(/Result/), "saved 5 hours a week");
    expect(screen.getByText("Saved 5 hours a week.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add project" }));
    expect(onAdd).toHaveBeenCalledWith({
      name: "Invoice Bot",
      tech: ["Python", "Zapier"],
      date: null,
      bullets: ["Built a bot that checks invoices using Python, Zapier.", "Saved 5 hours a week."],
    });
  });
});

describe("Editor", () => {
  it("edits contact, skills and roles", async () => {
    const user = userEvent.setup();
    function Harness() {
      const [c, setC] = useState(emptyContent());
      return (
        <>
          <Editor content={c} onChange={setC} improve={null} />
          <output data-testid="value">{JSON.stringify(c)}</output>
        </>
      );
    }
    render(<Harness />);
    await user.type(screen.getByLabelText("Full name"), "Asha Rao");
    await user.type(screen.getByRole("textbox", { name: /^Skills \(/ }), "SQL, Figma");
    await user.click(screen.getByRole("button", { name: "+ Add a role" }));
    await user.type(screen.getByLabelText("Job title"), "Analyst");
    const latest: ResumeContent = value();
    expect(latest.contact.full_name).toBe("Asha Rao");
    expect(latest.skills).toEqual(["SQL", "Figma"]);
    expect(latest.experience[0].title).toBe("Analyst");
    expect(
      screen.queryByRole("button", { name: /Suggest better wording/ }),
    ).not.toBeInTheDocument();
  });
});
