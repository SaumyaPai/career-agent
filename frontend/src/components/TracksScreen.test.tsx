import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { jsonResponse } from "@/test/fakeSupabase";
import type { Preset, Track } from "@/lib/types";
import { TracksScreen } from "./TracksScreen";

const preset = (slug: string, name: string): Preset => ({
  slug,
  name,
  description: `${name} roles`,
  title_synonyms: [name],
  keywords: ["roadmap"],
  min_years: 0,
  max_years: 2,
});
const PRESETS = [
  preset("ai-pm", "AI Product Manager"),
  preset("growth-pm", "Growth Product Manager"),
  preset("sde", "Software Engineer"),
  preset("business-analyst", "Business Analyst"),
];

let n = 0;
const track = (slug: string, over: Partial<Track> = {}): Track => ({
  ...PRESETS.find((p) => p.slug === slug)!,
  id: `t${++n}`,
  preset_slug: slug,
  cities: ["Bangalore", "Mumbai"],
  remote_ok: true,
  industries: ["SaaS"],
  min_years: 0,
  max_years: 2,
  priority: 1,
  active: true,
  created_at: "",
  updated_at: "",
  ...over,
});

function mockApi(tracks: Track[], onPost?: (body: Record<string, unknown>) => Response) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/tracks/presets")) return jsonResponse(PRESETS);
    if (url.endsWith("/me/tracks") && (init?.method ?? "GET") === "GET")
      return jsonResponse(tracks);
    if (url.endsWith("/me/tracks") && init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      return onPost ? onPost(body) : jsonResponse(track(body.preset_slug, body), 201);
    }
    throw new Error(`unexpected ${url}`);
  });
}

describe("TracksScreen (T1.9, T1.10)", () => {
  it("adds a preset track using the cities from an existing track", async () => {
    const fetchMock = mockApi([track("ai-pm", { cities: ["Bangalore", "Mumbai", "Hyderabad"] })]);
    const user = userEvent.setup();
    render(<TracksScreen token="tok" />);
    const add = await screen.findByRole("region", { name: "Add a job track" });
    // presets already in use are not offered again
    expect(within(add).queryByText("AI Product Manager")).not.toBeInTheDocument();
    await user.click(within(add).getByRole("button", { name: /Growth Product Manager/ }));
    expect(screen.getByText("Hyderabad")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add track" }));

    const post = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    const body = JSON.parse(String(post[1]!.body));
    expect(body).toMatchObject({
      preset_slug: "growth-pm",
      cities: ["Bangalore", "Mumbai", "Hyderabad"],
      industries: ["SaaS"],
      priority: 2,
      active: true,
    });
    expect(
      await screen.findByRole("heading", { name: "Growth Product Manager" }),
    ).toBeInTheDocument();
  });

  it("adds the 4th track as paused and blocks resuming it", async () => {
    mockApi([track("ai-pm"), track("growth-pm", { priority: 2 }), track("sde", { priority: 3 })]);
    const user = userEvent.setup();
    render(<TracksScreen token="tok" />);
    expect(await screen.findByText(/3 active now/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Business Analyst/ }));
    expect(screen.getByText(/will be added as paused/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add track" }));
    const card = (await screen.findByRole("heading", { name: "Business Analyst" })).closest(
      "article",
    )!;
    expect(within(card).getByText("Paused")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Resume" })).toBeDisabled();
  });

  it("shows the server's message when adding fails", async () => {
    mockApi([], () => jsonResponse({ detail: "You can have up to 3 active tracks." }, 409));
    const user = userEvent.setup();
    render(<TracksScreen token="tok" />);
    await user.click(await screen.findByRole("button", { name: /Software Engineer/ }));
    await user.click(screen.getByRole("button", { name: "Add track" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("up to 3 active");
  });

  it("checks years are in order before saving", async () => {
    const fetchMock = mockApi([]);
    const user = userEvent.setup();
    render(<TracksScreen token="tok" />);
    await user.click(await screen.findByRole("button", { name: /Software Engineer/ }));
    await user.selectOptions(screen.getByLabelText("Min years"), "5");
    await user.click(screen.getByRole("button", { name: "Add track" }));
    expect(screen.getByRole("alert")).toHaveTextContent("can't be more than");
    expect(fetchMock.mock.calls.some(([, i]) => i?.method === "POST")).toBe(false);
  });

  it("checks custom track inputs before asking the server", async () => {
    const fetchMock = mockApi([]);
    const user = userEvent.setup();
    render(<TracksScreen token="tok" />);
    await user.click(await screen.findByRole("button", { name: /custom track/ }));
    await user.type(screen.getByLabelText("Track name"), "Solutions Engineer");
    await user.type(screen.getByLabelText("Job description 1"), "short");
    await user.click(screen.getByRole("button", { name: "Make a draft" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 2");
    expect(fetchMock).toHaveBeenCalledTimes(2); // only the initial loads
  });
});
