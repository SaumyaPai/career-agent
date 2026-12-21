import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { CityList } from "./CityList";

function Harness({ start }: { start: string[] }) {
  const [cities, setCities] = useState(start);
  return (
    <>
      <CityList idPrefix="t" cities={cities} onChange={setCities} />
      <output>{cities.join("|")}</output>
    </>
  );
}

const value = () => screen.getByRole("status").textContent;

describe("CityList (T1.9: max 5 cities, order)", () => {
  it("adds, reorders and removes cities", async () => {
    const user = userEvent.setup();
    render(<Harness start={["Bangalore", "Mumbai"]} />);
    await user.type(screen.getByLabelText("Add a city"), "Hyderabad{Enter}");
    expect(value()).toBe("Bangalore|Mumbai|Hyderabad");
    await user.click(screen.getByRole("button", { name: "Move Hyderabad up" }));
    expect(value()).toBe("Bangalore|Hyderabad|Mumbai");
    expect(screen.getByRole("button", { name: "Move Bangalore up" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Remove Bangalore" }));
    expect(value()).toBe("Hyderabad|Mumbai");
  });

  it("refuses duplicates and more than 5", async () => {
    const user = userEvent.setup();
    render(<Harness start={["A", "B", "C", "D"]} />);
    await user.type(screen.getByLabelText("Add a city"), "a{Enter}");
    expect(screen.getByRole("alert")).toHaveTextContent("already");
    await user.clear(screen.getByLabelText("Add a city"));
    await user.type(screen.getByLabelText("Add a city"), "E{Enter}");
    expect(value()).toBe("A|B|C|D|E");
    expect(screen.queryByLabelText("Add a city")).not.toBeInTheDocument();
  });
});
