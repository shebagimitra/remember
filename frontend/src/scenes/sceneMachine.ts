// Pure state machine for SceneHost: idle -> playing -> resolving -> revealed, or resting.
// It holds no clock. SceneHost sends MIN_PLAY_ELAPSED and TIMEOUT from its timers.

export type Outcome = "pending" | "found" | "none";
export type Resolved = "found" | "none";
export type ResultKind = "reveal" | "crisis" | "none" | "error";

export type SceneState =
  | { name: "idle" }
  | { name: "playing"; outcome: Outcome; minPlayed: boolean }
  | { name: "resolving"; outcome: Resolved }
  | { name: "revealed"; outcome: Resolved }
  | { name: "resting" };

export type SceneEvent =
  | { type: "DIRECTION_VALID" }
  | { type: "DIRECTION_INVALID" }
  | { type: "RESULT"; kind: ResultKind }
  | { type: "MIN_PLAY_ELAPSED" }
  | { type: "RESOLVE_DONE" }
  | { type: "TIMEOUT" };

export const INITIAL_STATE: SceneState = { name: "idle" };

function settle(state: Extract<SceneState, { name: "playing" }>): SceneState {
  if (state.outcome !== "pending" && state.minPlayed) {
    return { name: "resolving", outcome: state.outcome };
  }
  return state;
}

export function sceneReducer(state: SceneState, event: SceneEvent): SceneState {
  switch (state.name) {
    case "idle":
      if (event.type === "DIRECTION_VALID") {
        return { name: "playing", outcome: "pending", minPlayed: false };
      }
      if (event.type === "DIRECTION_INVALID") return { name: "resting" };
      return state;
    case "playing":
      switch (event.type) {
        case "RESULT":
          if (event.kind === "error") return { name: "resting" };
          if (state.outcome !== "pending") return state;
          return settle({ ...state, outcome: event.kind === "none" ? "none" : "found" });
        case "MIN_PLAY_ELAPSED":
          return settle({ ...state, minPlayed: true });
        case "TIMEOUT":
          return state.outcome === "pending" ? { name: "resting" } : state;
        default:
          return state;
      }
    case "resolving":
      return event.type === "RESOLVE_DONE" ? { name: "revealed", outcome: state.outcome } : state;
    case "revealed":
    case "resting":
      return state;
  }
}
