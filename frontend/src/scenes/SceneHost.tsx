import { useCallback, useEffect, useMemo, useReducer, useRef } from "react";
import type { ComponentType } from "react";
import type { CheckinResult, RevealDirection, RevealPayload, CrisisPayload, SceneId } from "../api/types";
import { RestingNotice } from "../components/RestingNotice";
import { SceneALantern, SceneBFog, SceneCFirefly, SceneDPumpkin } from "./library";
import type { SceneProps } from "./library";
import { NoneScreen } from "./NoneScreen";
import { INITIAL_STATE, sceneReducer } from "./sceneMachine";
import { validateDirection } from "./sceneSpecs";
import "./scenes.css";

export const MIN_PLAY_MS = 2000;
export const HARD_TIMEOUT_MS = 12_000;

const SCENES: Record<SceneId, ComponentType<SceneProps>> = {
  lantern: SceneALantern,
  fog: SceneBFog,
  firefly: SceneCFirefly,
  pumpkin: SceneDPumpkin,
};

export interface SceneHostProps {
  /** Null renders nothing (idle). */
  direction: RevealDirection | null;
  /** Null while the check-in is still pending. */
  result: CheckinResult | null;
  onReveal: (payload: RevealPayload | CrisisPayload) => void;
  /** "Back to check-in" on the none screen. */
  onDone: () => void;
  /** "Try again" on the resting screen. */
  onRetry: () => void;
  minPlayMs?: number;
  timeoutMs?: number;
}

/**
 * Plays a buffer scene for at least minPlayMs, then resolves to a reveal hand-off, the none
 * screen, or the resting screen. Mount a new instance (new key) for every check-in.
 * The host takes no check-in text, so it cannot echo any.
 */
export function SceneHost({
  direction,
  result,
  onReveal,
  onDone,
  onRetry,
  minPlayMs = MIN_PLAY_MS,
  timeoutMs = HARD_TIMEOUT_MS,
}: SceneHostProps) {
  const [state, dispatch] = useReducer(sceneReducer, INITIAL_STATE);
  const checked = useMemo(() => (direction === null ? null : validateDirection(direction)), [direction]);
  const started = state.name !== "idle";

  useEffect(() => {
    if (checked === null) return;
    dispatch({ type: checked.ok ? "DIRECTION_VALID" : "DIRECTION_INVALID" });
  }, [checked]);

  // `started` is a dependency so a result that was present at mount is re-sent once playing.
  useEffect(() => {
    if (result !== null) dispatch({ type: "RESULT", kind: result.kind });
  }, [result, started]);

  useEffect(() => {
    if (!started) return;
    const minTimer = setTimeout(() => dispatch({ type: "MIN_PLAY_ELAPSED" }), minPlayMs);
    const hardTimer = setTimeout(() => dispatch({ type: "TIMEOUT" }), timeoutMs);
    return () => {
      clearTimeout(minTimer);
      clearTimeout(hardTimer);
    };
  }, [started, minPlayMs, timeoutMs]);

  // Stable identity: the scenes clear their timers when this callback changes.
  const handleResolved = useCallback(() => dispatch({ type: "RESOLVE_DONE" }), []);

  const handedOff = useRef(false);
  useEffect(() => {
    if (state.name !== "revealed" || state.outcome !== "found" || handedOff.current) return;
    if (result !== null && (result.kind === "reveal" || result.kind === "crisis")) {
      handedOff.current = true;
      onReveal(result);
    }
  }, [state, result, onReveal]);

  if (state.name === "resting") {
    return (
      <div className="scene-host" data-testid="scene-host" data-state="resting">
        <RestingNotice onRetry={onRetry} />
      </div>
    );
  }
  if (state.name === "revealed" && state.outcome === "none" && result?.kind === "none") {
    return (
      <div className="scene-host" data-testid="scene-host" data-state="revealed">
        <NoneScreen message={result.message} onDone={onDone} />
      </div>
    );
  }
  if (state.name === "idle" || checked === null || !checked.ok) return null;

  const Scene = SCENES[checked.value.scene];
  return (
    <div className="scene-host" data-testid="scene-host" data-state={state.name} data-scene={checked.value.scene}>
      <Scene
        direction={checked.value}
        resolveOutcome={state.outcome}
        onResolved={handleResolved}
        minPlayMs={minPlayMs}
        timeoutMs={Number.POSITIVE_INFINITY}
      />
    </div>
  );
}
