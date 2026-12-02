import { describe, expect, it } from "vitest";
import { INITIAL_STATE, sceneReducer } from "./sceneMachine";
import type { SceneEvent, SceneState } from "./sceneMachine";

function run(events: SceneEvent[], from: SceneState = INITIAL_STATE): SceneState {
  return events.reduce(sceneReducer, from);
}

describe("sceneReducer", () => {
  it("moves idle -> playing -> resolving -> revealed only after a result and the minimum play time", () => {
    expect(run([{ type: "DIRECTION_VALID" }])).toEqual({ name: "playing", outcome: "pending", minPlayed: false });
    // A result alone, or the minimum alone, does not start the resolve (either order).
    const resultFirst = run([{ type: "DIRECTION_VALID" }, { type: "RESULT", kind: "none" }]);
    expect(resultFirst.name).toBe("playing");
    expect(run([{ type: "DIRECTION_VALID" }, { type: "MIN_PLAY_ELAPSED" }]).name).toBe("playing");
    const resolving = run([{ type: "RESULT", kind: "reveal" }, { type: "MIN_PLAY_ELAPSED" }], {
      name: "playing",
      outcome: "pending",
      minPlayed: false,
    });
    expect(resolving).toEqual({ name: "resolving", outcome: "found" });
    const minFirst = run([{ type: "MIN_PLAY_ELAPSED" }, { type: "RESULT", kind: "crisis" }], {
      name: "playing",
      outcome: "pending",
      minPlayed: false,
    });
    expect(minFirst).toEqual({ name: "resolving", outcome: "found" });
    expect(run([{ type: "RESOLVE_DONE" }], resolving)).toEqual({ name: "revealed", outcome: "found" });
    // RESOLVE_DONE before the resolve was allowed is ignored.
    expect(run([{ type: "RESOLVE_DONE" }], resultFirst)).toEqual(resultFirst);
  });

  it("sends errors, invalid directions, and a timeout without a result to resting, never to none", () => {
    expect(run([{ type: "DIRECTION_INVALID" }])).toEqual({ name: "resting" });
    const playing = run([{ type: "DIRECTION_VALID" }]);
    expect(run([{ type: "RESULT", kind: "error" }], playing)).toEqual({ name: "resting" });
    expect(run([{ type: "TIMEOUT" }], playing)).toEqual({ name: "resting" });
    // The first result wins, and a timeout after a result does not discard it.
    const none = run([{ type: "RESULT", kind: "none" }], playing);
    expect(run([{ type: "TIMEOUT" }], none)).toEqual(none);
    expect(run([{ type: "RESULT", kind: "reveal" }], none)).toEqual(none);
    // resting and revealed are terminal.
    const resting: SceneState = { name: "resting" };
    const revealed: SceneState = { name: "revealed", outcome: "none" };
    for (const event of [
      { type: "RESULT", kind: "none" },
      { type: "DIRECTION_VALID" },
      { type: "MIN_PLAY_ELAPSED" },
      { type: "RESOLVE_DONE" },
    ] satisfies SceneEvent[]) {
      expect(sceneReducer(resting, event)).toBe(resting);
      expect(sceneReducer(revealed, event)).toBe(revealed);
    }
  });
});
