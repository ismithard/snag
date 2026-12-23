import { useState } from "react";
import { Tag } from "../components/Tag";
import { supabase } from "../lib/supabase";

export function SignIn() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    setBusy(false);
    if (error) {
      setError(
        error.message.toLowerCase().includes("invalid")
          ? "That email and password don't match. Check for typos; the password is case-sensitive."
          : "Couldn't sign in: " + error.message,
      );
    }
  };

  return (
    <main className="signin">
      <div>
        <div className="signin-mark">
          <Tag score={92} hot size="lg" />
          <h1>Snag</h1>
        </div>
        <p className="signin-lede">Underpriced clothes on eBay and Poshmark, found for you every hour.</p>
      </div>

      <form className="form" onSubmit={submit} style={{ marginTop: 40 }}>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            className="input"
            type="email"
            autoComplete="username"
            inputMode="email"
            autoCapitalize="none"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            className="input"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="btn btn-primary btn-block" disabled={busy} type="submit">
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="muted" style={{ fontSize: 14, margin: 0 }}>
          Forgot your password? Ask Ieuan to reset it.
        </p>
      </form>
    </main>
  );
}
