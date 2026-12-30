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

  it("creates an account with an invite code, then signs in (T4.7)", async () => {
    const { auth, user } = setup();
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ detail: "That invite code isn't valid, or it was already used." }),
          {
            status: 403,
            headers: { "Content-Type": "application/json" },
          },
        ),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ created: true }), { status: 201 }));
    await user.click(screen.getByRole("button", { name: /Create an account/ }));
    await user.type(screen.getByLabelText("Email"), "me@example.com");
    await user.type(screen.getByLabelText(/Password/), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 8");

    await user.type(screen.getByLabelText(/Password/), "-enough");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByRole("alert")).toHaveTextContent("invite code");
    expect(fetchMock).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Invite code"), "abcd2345");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("isn't valid");
    expect(auth.signInWithPassword).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Create account" }));
    await vi.waitFor(() =>
      expect(auth.signInWithPassword).toHaveBeenCalledWith({
        email: "me@example.com",
        password: "short-enough",
      }),
    );
    const [url, init] = fetchMock.mock.calls[1];
    expect(String(url)).toMatch(/\/signup$/);
    expect(JSON.parse(String(init!.body))).toEqual({
      email: "me@example.com",
      password: "short-enough",
      invite_code: "ABCD2345",
    });
    fetchMock.mockRestore();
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

describe("SignIn messages (T1.10)", () => {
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

describe("readLinkError (T1.11)", () => {
  it("explains expired links and ignores normal addresses", async () => {
    const { readLinkError } = await import("./AuthProvider");
    expect(readLinkError("")).toBeNull();
    expect(readLinkError("#access_token=abc")).toBeNull();
    expect(
      readLinkError(
        "#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid",
      ),
    ).toMatch(/expired or was already used/);
    expect(readLinkError("#error=server_error&error_description=Something+broke")).toBe(
      "Something broke",
    );
  });
});
