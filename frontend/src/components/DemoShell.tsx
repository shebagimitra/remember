import { useCallback, useEffect, useMemo, useState } from "react";
import type { ApiClient, AppState } from "../api/types";
import { MoonDial } from "./MoonDial";
import { RecipientPane } from "./RecipientPane";
import { RestingNotice } from "./RestingNotice";
import { SenderPane } from "./SenderPane";

interface Props {
  client: ApiClient;
  pollIntervalMs?: number;
  timeoutMs?: number;
  minPlayMs?: number;
}

export function DemoShell({ client, pollIntervalMs, timeoutMs, minPlayMs }: Props) {
  const [state, setState] = useState<AppState | null>(null);
  const [baseNow, setBaseNow] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [actingAs, setActingAs] = useState("");
  const [epoch, setEpoch] = useState(0);

  const [attempt, setAttempt] = useState(0);
  const reload = useCallback(() => setAttempt((value) => value + 1), []);

  useEffect(() => {
    let live = true;
    client
      .ensureSession()
      .then(() => client.getState())
      .then((next) => {
        if (!live) return;
        setState(next);
        setBaseNow(next.now);
        setFailed(false);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [client, attempt]);

  const senders = useMemo(() => {
    if (state === null) return [];
    const ids = new Set(state.relationships.map((rel) => rel.sender_id));
    return state.people.filter((person) => ids.has(person.id));
  }, [state]);

  const recipient = useMemo(() => {
    if (state === null) return null;
    const rel = state.relationships[0];
    return state.people.find((person) => person.id === rel?.recipient_id) ?? null;
  }, [state]);

  const sender = senders.find((person) => person.id === actingAs) ?? senders[0] ?? null;

  async function setClock(iso: string) {
    try {
      const now = await client.setClock(iso);
      setState((prev) => (prev === null ? prev : { ...prev, now }));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }

  async function resetSandbox() {
    try {
      await client.resetSandbox();
      setActingAs("");
      setEpoch((value) => value + 1);
      reload();
    } catch {
      setFailed(true);
    }
  }

  if (state === null || baseNow === null) {
    return failed ? (
      <main className="shell">
        <RestingNotice onRetry={reload} />
      </main>
    ) : (
      <main className="shell" aria-busy="true">
        <p>Lighting the lanternÃ¢â‚¬Â¦</p>
      </main>
    );
  }

  return (
    <main className="shell">
      <header className="shell-bar">
        <h1>Remember</h1>
        <label>
          Acting as
          <select value={sender?.id ?? ""} onChange={(event) => setActingAs(event.target.value)}>
            {senders.map((person) => (
              <option key={person.id} value={person.id}>
                {person.name}
              </option>
            ))}
          </select>
        </label>
        <MoonDial key={`${epoch}-${baseNow}`} baseNow={baseNow} now={state.now} onSet={setClock} />
        <button type="button" onClick={() => void resetSandbox()}>
          Reset demo
        </button>
      </header>
      {failed && <RestingNotice onRetry={reload} />}
      <div className="panes" key={epoch}>
        {recipient !== null && (
          <RecipientPane
            client={client}
            recipient={recipient}
            senders={senders}
            chips={state.chips}
            pollIntervalMs={pollIntervalMs}
            timeoutMs={timeoutMs}
              minPlayMs={minPlayMs}
          />
        )}
        {sender !== null && (
          <SenderPane
            key={sender.id}
            client={client}
            sender={sender}
            people={state.people}
            relationships={state.relationships}
          />
        )}
      </div>
    </main>
  );
}


