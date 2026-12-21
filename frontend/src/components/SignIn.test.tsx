import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { fakeSupabase } from "@/test/fakeSupabase";
import { RequireLogin } from "./AppShell";
import { AuthProvider } from "./AuthProvider";
import { authMessage, SignIn } from "./SignIn";

function setup() {
  const fake = fakeSupabase();
  render(
    <AuthProvider client={fake.client}>
      <SignIn />
    </AuthProvider>,
  );
  return { ...fake, user: userEvent.setup() };
}

describe("SignIn with password (T1.10)", () => {
  it("checks the email, then signs in", async () => {
    const { auth, user } = setup();
    await user.type(screen.getByLabelText("Email"), "not-an-email");
    await user.type(screen.getByLabelText("Password"), "secret-pass");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(screen.getByRole("alert")).toHaveTextContent("valid email");
    expect(auth.signInWithPassword).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Email"));
    await user.type(screen.getByLabelText("Email"), " me@example.com ");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(auth.signInWithPassword).toHaveBeenCalledWith({
      email: "me@example.com",
      password: "secret-pass",
    });
  });

  it("says plainly when the password is wrong", async () => {
    const { auth, user } = setup();
    auth.signInWithPassword.mockResolvedValue({
      data: {},
      error: { message: "Invalid login credentials", status: 400 },
    });
    await user.type(screen.getByLabelText("Email"), "me@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong-pass");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password.");
  });

  it("creates an account and asks to confirm the email", async () => {
    const { auth, user } = setup();
    await user.click(screen.getByRole("button", { name: /Create an account/ }));
    await user.type(screen.getByLabelText("Email"), "me@example.com");
    await user.type(screen.getByLabelText(/Password/), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 8");
    expect(auth.signUp).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText(/Password/), "-enough");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(auth.signUp).toHaveBeenCalledWith(
      expect.objectContaining({ email: "me@example.com", password: "short-enough" }),
    );
    expect(await screen.findByText(/confirmation link/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Back to sign in" }));
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });

  it("sends a password reset email", async () => {
    const { auth, user } = setup();
    await user.click(screen.getByRole("button", { name: "Forgot password?" }));
    await user.type(screen.getByLabelText("Email"), "me@example.com");
    await user.click(screen.getByRole("button", { name: "Email me a reset link" }));
    expect(auth.resetPasswordForEmail).toHaveBeenCalledWith(
      "me@example.com",
      expect.objectContaining({ redirectTo: expect.stringMatching(/\/profile$/) }),
    );
    expect(await screen.findByText(/password reset link/)).toBeInTheDocument();
  });
});

describe("SignIn with an email link (T1.10)", () => {
  it("sends the link and accepts a code", async () => {
    const { auth, user } = setup();
    await user.click(screen.getByRole("button", { name: /sign-in link instead/ }));
    await user.type(screen.getByLabelText("Email"), "me@example.com");
    await user.click(screen.getByRole("button", { name: "Email me a sign-in link" }));
    expect(auth.signInWithOtp).toHaveBeenCalledWith(
      expect.objectContaining({ email: "me@example.com" }),
    );
    expect(await screen.findByText(/Tap the link in that email/)).toBeInTheDocument();
    await user.click(screen.getByText("Got a code instead?"));
    await user.type(screen.getByLabelText("Code"), "123 456");
    await user.click(screen.getByRole("button", { name: "Sign in with code" }));
    expect(auth.verifyOtp).toHaveBeenCalledWith({
      email: "me@example.com",
      token: "123456",
      type: "email",
    });
  });

  it("explains when sign-in is not configured", () => {
    render(
      <AuthProvider client={null}>
        <SignIn />
      </AuthProvider>,
    );
    expect(screen.getByText(/isn't set up yet/)).toBeInTheDocument();
  });

  it("translates rate limits", () => {
    expect(authMessage({ message: "email rate limit exceeded", status: 429 })).toMatch(
      /wait a while/,
    );
    expect(authMessage({ message: "Email not confirmed" })).toMatch(/Confirm your email/);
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

  it("asks for a new password after a reset link", async () => {
    const { client, auth } = fakeSupabase({ access_token: "abc" });
    let fire: (event: string, s: unknown) => void = () => {};
    auth.onAuthStateChange.mockImplementation((cb: typeof fire) => {
      fire = cb;
      return { data: { subscription: { unsubscribe: vi.fn() } } };
    });
    const user = userEvent.setup();
    render(
      <AuthProvider client={client}>
        <RequireLogin>{() => <p>secret</p>}</RequireLogin>
      </AuthProvider>,
    );
    await screen.findByText("secret");
    await import("@testing-library/react").then(({ act }) =>
      act(() => fire("PASSWORD_RECOVERY", { access_token: "abc" })),
    );
    await user.type(screen.getByLabelText(/New password/), "brand-new-pass");
    await user.click(screen.getByRole("button", { name: "Save new password" }));
    expect(auth.updateUser).toHaveBeenCalledWith({ password: "brand-new-pass" });
    expect(await screen.findByText("secret")).toBeInTheDocument();
  });
});
