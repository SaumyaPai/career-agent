import { describe, expect, it } from "vitest";
import { tidyOcrText } from "./ocr";

describe("tidyOcrText (T2.9: job description from screenshots)", () => {
  it("joins lines broken by the screen width and keeps bullets and paragraphs", () => {
    const raw = [
      "About the job",
      "",
      "We are looking for a Product Manager to own our",
      "onboarding funnel and work with design and engi-",
      "neering.",
      "",
      "* 1-2 years of experience with SQL",
      "e Strong A/B testing skills",
      "|||",
      "",
      "",
      "",
      "Apply",
    ].join("\n");
    expect(tidyOcrText(raw)).toBe(
      [
        "About the job",
        "",
        "We are looking for a Product Manager to own our onboarding funnel and work with design and engineering.",
        "",
        "• 1-2 years of experience with SQL",
        "• Strong A/B testing skills",
        "",
        "Apply",
      ].join("\n"),
    );
  });
});
