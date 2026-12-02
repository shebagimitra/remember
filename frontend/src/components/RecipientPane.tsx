import { useCallback, useEffect, useRef, useState } from "react";
import type {
  ApiClient,
  CheckinRequest,
  CheckinResult,
  ChipDefinition,
  CrisisPayload,
  Person,
  RevealDirection,
  RevealPayload,
} from "../api/types";
import { SceneHost } from "../scenes";
import { RestingNotice } from "./RestingNotice";
import { ResultView } from "./ResultView";

export const POLL_INTERVAL_MS = 500;

type Phase =
  | { name: "idle" }
  | { name: "waiting"; key: number; direction: RevealDirection; result: CheckinResult | null }
  | { name: "done"; result: RevealPayload | CrisisPayload }
  | { name: "error" };

interface Props {
  client: ApiClient;
  recipient: Person;
  senders: Person[];
  /** Always the fixed chip menu from the API state, whatever notes exist. */
  chips: ChipDefinition[];
  pollIntervalMs?: number;
  /** Forwarded to SceneHost, which owns the hard timeout and the resting screen. */
  timeoutMs?: number;
  minPlayMs?: number;
}

export function RecipientPane({
  client,
  recipient,
  senders,
  chips,
  pollIntervalMs = POLL_INTERVAL_MS,
  timeoutMs,
  minPlayMs,
}: Props) {
  const [text, setText] = useState("");
  const [filter, setFilter] = useState("");
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const lastRequest = useRef<CheckinRequest | null>(null);
  const run = useRef(0);
  const checkinKey = useRef(0);

  useEffect(
    () => () => {
      run.current += 1;
    },
    [],
  );

  const submit = useCallback(
    async (request: CheckinRequest) => {
      lastRequest.current = request;
      run.current += 1;
      const mine = run.current;
      const live = () => run.current === mine;
      try {
        const accepted = await client.postCheckin(request);
        if (!live()) return;
        checkinKey.current += 1;
        const key = checkinKey.current;
        const { direction } = accepted;
        setPhase({ name: "waiting", key, direction, result: null });
        for (;;) {
          const poll = await client.pollCheckin(accepted.result_id);
          if (!live()) return;
          if (poll.status === "ready") {
            setPhase({ name: "waiting", key, direction, result: poll.result });
            return;
          }
          await new Promise((resolve) => setTimeout(resolve, pollIntervalMs));
          if (!live()) return;
        }
      } catch {
        if (live()) setPhase({ name: "error" });
      }
    },
    [client, pollIntervalMs],
  );

  const request = (input: { text: string | null; chip_id: string | null }): CheckinRequest => ({
    recipient_id: recipient.id,
    text: input.text,
    chip_id: input.chip_id,
    person_filter_id: filter === "" ? null : filter,
  });

  const handleReveal = useCallback((payload: RevealPayload | CrisisPayload) => {
    run.current += 1;
    setPhase({ name: "done", result: payload });
  }, []);
  const retry = () => {
    if (lastRequest.current !== null) void submit(lastRequest.current);
  };
  const reset = () => {
    run.current += 1;
    setPhase({ name: "idle" });
  };

  const busy = phase.name === "waiting";
  const canSend = !busy && text.trim() !== "";

  return (
    <section className="pane recipient-pane" aria-label="Recipient">
      <h2>{recipient.name}</h2>
      {(phase.name === "idle" || phase.name === "waiting") && (
        <>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (canSend) void submit(request({ text, chip_id: null }));
            }}
          >
            <label>
              How are you feeling?
              <textarea value={text} onChange={(event) => setText(event.target.value)} rows={3} />
            </label>
            <label>
              From
              <select value={filter} onChange={(event) => setFilter(event.target.value)}>
                <option value="">Anyone</option>
                {senders.map((person) => (
                  <option key={person.id} value={person.id}>
                    {person.name}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={!canSend}>
              Check in
            </button>
          </form>
          <div className="chip-row" role="group" aria-label="Quick requests">
            {chips.map((chip) => (
              <button
                key={chip.id}
                type="button"
                className="chip"
                disabled={busy}
                onClick={() => void submit(request({ text: null, chip_id: chip.id }))}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </>
      )}
      {phase.name === "waiting" && (
        <SceneHost
          key={phase.key}
          direction={phase.direction}
          result={phase.result}
          onReveal={handleReveal}
          onDone={reset}
          onRetry={retry}
          timeoutMs={timeoutMs}
          minPlayMs={minPlayMs}
        />
      )}
      {phase.name === "done" && <ResultView result={phase.result} onRetry={retry} onDone={reset} />}
      {phase.name === "error" && <RestingNotice onRetry={retry} />}
    </section>
  );
}
