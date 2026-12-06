"use client";

/**
 * Connect an AI model by pasting an API key.
 *
 * The key goes straight to this AccessLayer's own server, which checks it with
 * Anthropic (a free request that lists the model) before saving it. The
 * server never sends it back; the page only ever shows its last four
 * characters. Only the person running AccessLayer can change it: from the
 * same computer, or with the admin token.
 */

import { CheckCircle2, KeyRound } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { type AIConnection, ApiError, aiSettings } from "@/lib/api";

export function AIConnectionForm() {
  const [state, setState] = useState<AIConnection | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [key, setKey] = useState("");
  const [model, setModel] = useState("claude-opus-5-5");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const keyRef = useRef<HTMLInputElement>(null);
  const ids = { key: useId(), model: useId(), token: useId(), error: useId() };

  const load = useCallback(async (adminToken?: string) => {
    try {
      const next = await aiSettings.get(adminToken);
      setState(next);
      if (next.model) setModel(next.model);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : "Settings could not be loaded.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loadError) return <p className="notice">{loadError}</p>;
  if (!state) return <p className="hint">Loading…</p>;

  async function connect(e: React.FormEvent) {
    e.preventDefault();
    if (!key.trim() || busy) {
      keyRef.current?.focus();
      return;
    }
    setBusy(true);
    setError(null);
    setMessage("Checking the key with Anthropic…");
    try {
      const next = await aiSettings.connect({ api_key: key.trim(), model }, token || undefined);
      setState(next);
      setKey("");
      setMessage(`Connected. ${next.model_label} is ready to use.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The key could not be saved.");
      setMessage("");
      keyRef.current?.focus();
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    setBusy(true);
    setError(null);
    try {
      const next = await aiSettings.disconnect(token || undefined);
      setState(next);
      setMessage(
        next.connected ? "The saved key was removed; the server’s own setup is used." : "Disconnected.",
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The key could not be removed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack settings-page">
      <section className="card connection-status" aria-labelledby="status-heading">
        <h2 id="status-heading" className="visually-hidden">
          Status
        </h2>
        {state.connected ? (
          <p className="status-line">
            <CheckCircle2 size={20} aria-hidden="true" className="status-ok" />
            <span>
              <strong>Connected</strong> to {state.model_label ?? state.model}
              <span className="hint">
                {state.source === "app"
                  ? ` · key ending ${state.key_hint ?? "(hidden)"}`
                  : " · set up on the server (environment)"}
              </span>
            </span>
          </p>
        ) : (
          <p className="status-line">
            <KeyRound size={20} aria-hidden="true" />
            <span>
              <strong>Not connected.</strong> Reading, highlights, notes, practice cards and the
              calculator all work without a model.
            </span>
          </p>
        )}
      </section>

      {state.needs_admin_token && (
        <div className="card">
          <label htmlFor={ids.token} className="field-label">
            Admin token
          </label>
          <p className="hint">This server asks for its admin token before the AI connection can change.</p>
          <div className="inline-field">
            <input
              id={ids.token}
              type="password"
              autoComplete="off"
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
            <button type="button" className="button button-secondary" onClick={() => void load(token)}>
              Use token
            </button>
          </div>
        </div>
      )}

      {state.can_change ? (
        <form className="card stack" onSubmit={connect} aria-labelledby="connect-heading" noValidate>
          <h2 id="connect-heading">{state.source === "app" ? "Change the key or model" : "Connect Anthropic"}</h2>
          <div>
            <label htmlFor={ids.key} className="field-label">
              Anthropic API key
            </label>
            <p className="hint" id={`${ids.key}-hint`}>
              Create one in the Anthropic Console under API keys. It starts with{" "}
              <code>sk-ant-</code>.
            </p>
            <input
              id={ids.key}
              ref={keyRef}
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={key}
              placeholder={state.key_hint ? `Saved key ${state.key_hint}` : "sk-ant-…"}
              aria-describedby={`${ids.key}-hint${error ? ` ${ids.error}` : ""}`}
              aria-invalid={error ? true : undefined}
              onChange={(e) => setKey(e.target.value)}
            />
          </div>
          <fieldset>
            <legend className="field-label">Model</legend>
            <div className="choice-list">
              {Object.entries(state.models).map(([value, label]) => (
                <label key={value} className="choice">
                  <input
                    type="radio"
                    name={ids.model}
                    value={value}
                    checked={model === value}
                    onChange={() => setModel(value)}
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </fieldset>
          {error && (
            <p id={ids.error} className="error-text">
              {error}
            </p>
          )}
          <div className="row-end">
            {state.source === "app" && (
              <button type="button" className="button button-danger" onClick={() => void disconnect()} disabled={busy}>
                Remove key
              </button>
            )}
            <button type="submit" className="button" aria-disabled={busy}>
              {busy ? "Checking…" : "Check and connect"}
            </button>
          </div>
        </form>
      ) : (
        <p className="notice">
          Only the person running AccessLayer can change the AI connection: on the computer it runs
          on{state.needs_admin_token ? ", or with the admin token above" : ""}.
        </p>
      )}

      <p role="status" className="hint">
        {message}
      </p>

      <section className="card prose" aria-labelledby="privacy-heading">
        <h2 id="privacy-heading">What is sent, and where the key is kept</h2>
        <ul>
          <li>
            Nothing goes to Anthropic in the background. Text is sent only when someone asks for
            it: Explain, Ask, Write questions, or figure descriptions they turned on for an upload.
          </li>
          <li>
            The key is stored on this server, in its data folder, readable only by the account
            running AccessLayer. Pages never receive it back; they see its last four characters.
          </li>
          <li>Anthropic bills the key’s owner for what is used.</li>
        </ul>
      </section>
    </div>
  );
}
