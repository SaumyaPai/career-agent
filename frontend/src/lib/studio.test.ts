import { describe, expect, it } from "vitest";
import { cleanContent, emptyContent, projectBullets } from "./studio";

describe("projectBullets", () => {
  it("turns the guided answers into action-first bullets", () => {
    expect(
      projectBullets({
        what: "a tool that checks vendor invoices",
        why: "Stop manual checking.",
        tools: ["Python", "Zapier"],
        result: "cut checking time from 5 hours to 30 minutes a week",
      }),
    ).toEqual([
      "Built a tool that checks vendor invoices using Python, Zapier to stop manual checking.",
      "Cut checking time from 5 hours to 30 minutes a week.",
    ]);
  });

  it("keeps a verb the person already used and adds a placeholder for a missing result", () => {
    expect(
      projectBullets({ what: "Automated weekly reports", why: "", tools: [], result: "" }),
    ).toEqual(["Automated weekly reports.", "Saved [number] hours a week for [number] people."]);
  });
});

describe("cleanContent", () => {
  it("drops blanks and trims", () => {
    const c = emptyContent();
    c.contact.full_name = "  Asha  ";
    c.contact.email = "  ";
    c.contact.links = ["linkedin.com/in/x", " "];
    c.experience = [
      { title: " Analyst ", company: "Acme", bullets: ["Did a thing ", "", "  "] },
      { title: "", company: "", bullets: ["orphan"] },
    ];
    c.projects = [{ name: "", tech: [], bullets: [] }];
    const out = cleanContent(c);
    expect(out.contact).toMatchObject({
      full_name: "Asha",
      email: null,
      links: ["linkedin.com/in/x"],
    });
    expect(out.experience).toEqual([
      {
        title: "Analyst",
        company: "Acme",
        location: null,
        start: null,
        end: null,
        bullets: ["Did a thing"],
      },
    ]);
    expect(out.projects).toEqual([]);
  });
});
