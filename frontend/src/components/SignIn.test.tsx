import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { fakeSupabase } from "@/test/fakeSupabase";
import { RequireLogin } from "./AppShell";
import { AuthProvider } from "./AuthProvider";
import { SignIn } from "./SignIn";

describe("SignIn (T1.10)", () => {
  it("asks for a valid email, sends the link, then accepts the code", async () => {
    const { client, auth } = fakeSupabase();
    const user = userEvent.setup();
    render(
      <AuthProvider client={client}>
        <SignIn />
      </AuthProvider>,
    );
    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.click(screen.getByRole("button", { name: /email me/i }));
    expect(screen.getByRole("alert")).toHaveTextContent("valid email");
    expect(auth.signInWithOtp).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Email"));
    await user.type(screen.getByLabelText("Email"), " me@example.com ");
    await user.click(screen.getByRole("button", { name: /email me/i }));
    expect(auth.signInWithOtp).toHaveBeenCalledWith(
      expect.objectContaining({ email: "me@example.com" }),
    );
    expect(await screen.findByText("Check your email")).toBeInTheDocument();

    await user.click(screen.getByText("Got a code instead?"));
    await user.type(screen.getByLabelText("Code"), "123 456");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(auth.verifyOtp).toHaveBeenCalledWith({
      email: "me@example.com",
      token: "123456",
      type: "email",
    });
  });

  it("shows a bad-code message", async () => {
    const { client, auth } = fakeSupabase();
    auth.verifyOtp.mockResolvedValue({ error: { message: "expired" } });
    const user = userEvent.setup();
    render(
      <AuthProvider client={client}>
        <SignIn />
      </AuthProvider>,
    );
    await user.type(screen.getByLabelText("Email"), "me@example.com");
    await user.click(screen.getByRole("button", { name: /email me/i }));
    await user.click(await screen.findByText("Got a code instead?"));
    await user.type(screen.getByLabelText("Code"), "111111");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("didn't work");
  });

  it("explains when sign-in is not configured", () => {
    render(
      <AuthProvider client={null}>
        <SignIn />
      </AuthProvider>,
    );
    expect(screen.getByText(/isn't set up yet/)).toBeInTheDocument();
  });
});

describe("RequireLogin (T1.6, T1.10)", () => {
  it("shows sign-in when signed out", async () => {
    const { client } = fakeSupabase(null);
    render(
      <AuthProvider client={client}>
        <RequireLogin>{() => <p>secret</p>}</RequireLogin>
      </AuthProvider>,
    );
    expect(await screen.findByLabelText("Email")).toBeInTheDocument();
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
  });

  it("passes the token when signed in", async () => {
    const { client } = fakeSupabase({ access_token: "abc" });
    render(
      <AuthProvider client={client}>
        <RequireLogin>{(t) => <p>token {t}</p>}</RequireLogin>
      </AuthProvider>,
    );
    expect(await screen.findByText("token abc")).toBeInTheDocument();
  });
});
