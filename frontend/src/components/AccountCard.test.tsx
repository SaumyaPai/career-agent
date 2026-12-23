import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { fakeSupabase } from "@/test/fakeSupabase";
import { AccountCard } from "./AccountCard";
import { AuthProvider } from "./AuthProvider";

function setup() {
  const fake = fakeSupabase({ access_token: "abc" });
  fake.auth.getSession.mockResolvedValue({
    data: { session: { access_token: "abc", user: { email: "me@example.com" } } },
  });
  render(
    <AuthProvider client={fake.client}>
      <AccountCard />
    </AuthProvider>,
  );
  return { ...fake, user: userEvent.setup() };
}

describe("AccountCard (T1.12: set a password while signed in)", () => {
  it("sets a password for the signed-in account", async () => {
    const { auth, user } = setup();
    expect(await screen.findByText("me@example.com")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Set or change password" }));
    await user.type(screen.getByLabelText(/New password/), "short");
    await user.click(screen.getByRole("button", { name: "Save password" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 8");
    expect(auth.updateUser).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText(/New password/), "-but-longer");
    await user.click(screen.getByRole("button", { name: "Save password" }));
    expect(auth.updateUser).toHaveBeenCalledWith({ password: "short-but-longer" });
    expect(await screen.findByText(/Password saved/)).toBeInTheDocument();
  });

  it("shows Supabase's error plainly", async () => {
    const { auth, user } = setup();
    auth.updateUser.mockResolvedValue({
      data: {},
      error: { message: "New password should be different from the old password." },
    });
    await user.click(await screen.findByRole("button", { name: "Set or change password" }));
    await user.type(screen.getByLabelText(/New password/), "same-old-password");
    await user.click(screen.getByRole("button", { name: "Save password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("different from the old");
  });

  it("is hidden when signed out", () => {
    const { client } = fakeSupabase(null);
    const { container } = render(
      <AuthProvider client={client}>
        <AccountCard />
      </AuthProvider>,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
