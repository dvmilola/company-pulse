import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { signIn, signUp } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      if (mode === "login") await signIn(email, password);
      else await signUp(email, password);
      navigate("/companies");
    } catch (err) {
      setError(err instanceof Error ? err.message : "could not continue");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto max-w-[480px] px-6 py-16">
      <h1 className="text-[44px] leading-[1.3] tracking-[-0.66px]">
        {mode === "login" ? "Sign in" : "Create an account"}
      </h1>
      <p className="mt-3 text-slate">
        {mode === "login"
          ? "Use the account you registered with."
          : "The first account on a fresh database becomes admin."}
      </p>
      <form onSubmit={onSubmit} className="mt-8 space-y-4">
        <label className="block text-[14px] text-ash">
          Email
          <input
            className="mt-2 w-full rounded-[16px] border border-line bg-paper px-4 py-3 text-[16px] text-ink outline-none"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
        </label>
        <label className="block text-[14px] text-ash">
          Password
          <input
            className="mt-2 w-full rounded-[16px] border border-line bg-paper px-4 py-3 text-[16px] text-ink outline-none"
            type="password"
            minLength={8}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>
        {error ? <p className="text-[15px] text-ink">{error}</p> : null}
        <button
          type="submit"
          disabled={pending}
          className="rounded-full bg-ink px-5 py-2.5 text-[16px] text-paper disabled:opacity-60"
        >
          {pending ? "Working…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
      <p className="mt-6 text-[16px]">
        {mode === "login" ? (
          <Link to="/register" className="hover:underline">
            Need an account →
          </Link>
        ) : (
          <Link to="/login" className="hover:underline">
            Already registered →
          </Link>
        )}
      </p>
    </main>
  );
}
