import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AgentSettings, Invite } from "@/lib/agent";
import type { PushState } from "@/lib/push";
import { jsonResponse } from "@/test/fakeSupabase";
import { SettingsScreen } from "./SettingsScreen";

const SETTINGS: AgentSettings = {
  digest_hour: 7,
  timezone: "Asia/Kolkata",
  push_enabled: true,
  email_enabled: false,
  paused: false,
  push_devices: 0,
  email_available: false,
  is_owner: true,
};

function fakePush(start: PushState) {
  let state = start;
  return {
    state: vi.fn(async () => state),
    on: vi.fn(async () => {
      state = "on";
    }),
    off: vi.fn(async () => {
      state = "off";
    }),
  };
}

function mockApi(settings = SETTINGS) {
  const invites: Invite[] = [{ code: "ABCD2345", note: "Priya", used: false, created_at: "" }];
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input));
    const key = `${init?.method ?? "GET"} ${url.pathname}`;
    if (key === "GET /me/settings") return jsonResponse(settings);
    if (key === "PUT /me/settings")
      return jsonResponse({ ...settings, ...JSON.parse(String(init!.body)) });
    if (key === "POST /me/push/test") return jsonResponse({ sent: 1, gone: 0, failed: 0 });
    if (key === "GET /me/invites")
      return jsonResponse({ invites, users: 2, max_users: 20, signup_ready: true });
    if (key === "POST /me/invites") {
      invites.unshift({ code: "WXYZ6789", note: null, used: false, created_at: "" });
      return jsonResponse(invites[0], 201);
    }
    throw new Error(`unexpected ${key}`);
  });
}

afterEach(() => vi.restoreAllMocks());

describe("SettingsScreen (T4.6, T4.7)", () => {
  it("turns on notifications and sends a test", async () => {
    const fetchMock = mockApi();
    const push = fakePush("off");
    const user = userEvent.setup();
    render(<SettingsScreen token="tok" push={push} />);
    await user.click(await screen.findByRole("button", { name: "Turn on notifications" }));
    expect(push.on).toHaveBeenCalledWith("tok");
    expect(await screen.findByText(/Notifications are on for this phone/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send a test notification" }));
    expect(await screen.findByText(/Test sent/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith("/me/push/test"))).toBe(true);
  });

  it("tells iPhone Safari users to add the app to the Home Screen first", async () => {
    mockApi();
    render(<SettingsScreen token="tok" push={fakePush("install-first")} />);
    expect(await screen.findByText(/Add to Home Screen/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Turn on notifications" })).not.toBeInTheDocument();
  });

  it("saves the digest time and channels", async () => {
    const fetchMock = mockApi();
    const user = userEvent.setup();
    render(<SettingsScreen token="tok" push={fakePush("on")} />);
    await user.selectOptions(await screen.findByLabelText("Send it at"), "8");
    expect(screen.getByRole("checkbox", { name: /Email/ })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /Pause/ }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByText("Saved.")).toBeInTheDocument());
    const put = fetchMock.mock.calls.find(([, i]) => i?.method === "PUT")!;
    expect(JSON.parse(String(put[1]!.body))).toMatchObject({
      digest_hour: 8,
      push_enabled: true,
      email_enabled: false,
      paused: true,
    });
  });

  it("lets the owner make invite codes; others don't see invites", async () => {
    mockApi();
    const user = userEvent.setup();
    const { unmount } = render(<SettingsScreen token="tok" push={fakePush("on")} />);
    expect(
      await screen.findByText("2 of 20 people use the app. Each code works once."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "New invite code" }));
    await waitFor(() => expect(screen.getAllByTestId("invite-code")).toHaveLength(2));
    unmount();
    vi.restoreAllMocks();
    mockApi({ ...SETTINGS, is_owner: false });
    render(<SettingsScreen token="tok" push={fakePush("on")} />);
    await screen.findByRole("region", { name: "Morning digest" });
    expect(screen.queryByRole("region", { name: "Invite friends" })).not.toBeInTheDocument();
  });
});
