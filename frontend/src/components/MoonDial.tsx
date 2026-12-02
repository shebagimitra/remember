import { useState } from "react";

const DAY_MS = 86_400_000;
const MAX_DAYS = 90;
const PHASES = ["🌑", "🌒", "🌓", "🌔", "🌕", "🌖", "🌗", "🌘"] as const;

export function moonPhase(offsetDays: number): string {
  const index = Math.floor(((offsetDays % 30) / 30) * PHASES.length);
  return PHASES[index] ?? PHASES[0];
}

export function addDays(iso: string, days: number): string {
  return new Date(new Date(iso).getTime() + days * DAY_MS).toISOString();
}

interface Props {
  /** The demo date the dial counts forward from. */
  baseNow: string;
  /** The demo date the server currently holds. */
  now: string;
  onSet: (iso: string) => Promise<void>;
  disabled?: boolean;
}

export function MoonDial({ baseNow, now, onSet, disabled = false }: Props) {
  const [offset, setOffset] = useState(0);
  const target = addDays(baseNow, offset);
  return (
    <div className="moon-dial" role="group" aria-label="Demo clock">
      <span className="moon" aria-hidden="true">
        {moonPhase(offset)}
      </span>
      <label>
        Days ahead
        <input
          type="range"
          min={0}
          max={MAX_DAYS}
          step={1}
          value={offset}
          onChange={(event) => setOffset(Number(event.target.value))}
        />
      </label>
      <output aria-label="Dial date">{target.slice(0, 10)}</output>
      <button type="button" disabled={disabled || target === now} onClick={() => void onSet(target)}>
        Set date
      </button>
      <span className="clock-now" data-testid="demo-date">
        Demo date: {now.slice(0, 10)}
      </span>
    </div>
  );
}
