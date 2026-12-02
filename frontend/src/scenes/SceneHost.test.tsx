import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RESTING_MESSAGE } from "../api/types";
import type { CheckinResult, RevealDirection, RevealPayload, SceneId } from "../api/types";
import { SceneHost } from "./SceneHost";
import type { SceneHostProps } from "./SceneHost";
import { getSceneSpec } from "./sceneSpecs";

const SCENE_IDS: SceneId[] = ["lantern", "fog", "firefly", "pumpkin"];
const NONE_MESSAGE = "FIXTURE: Nothing for this moment. Come back whenever you like.";

const REVEAL: RevealPayload = {
  kind: "reveal",
  tier: "strong",
  framing: null,
  sender_name: "FIXTURE: Sam",
  type: "note",
  text: "FIXTURE: you did great",
  media_url: null,
  caption: null,
};
const NONE: CheckinResult = { kind: "none", message: NONE_MESSAGE, nudge_eligible: false };
const ERROR: CheckinResult = { kind: "error", code: "FIXTURE", message: "FIXTURE: detail", retryable: true };

function direction(scene: SceneId, overrides: Partial<RevealDirection> = {}): RevealDirection {
  return {
    scene,
    palette: "warm",
    speed: "normal",
    accessory: "none",
    ghost_mood: "cheeky",
    caption_id: 2,
    ...overrides,
  };
}

let reduced = false;

beforeEach(() => {
  reduced = false;
  vi.useFakeTimers();
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: reduced && query.includes("prefers-reduced-motion"),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
    onchange: null,
  }));
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

function mount(overrides: Partial<Pick<SceneHostProps, "direction" | "result">> = {}) {
  const props = {
    direction: direction("lantern"),
    result: null as CheckinResult | null,
    onReveal: vi.fn<SceneHostProps["onReveal"]>(),
    onDone: vi.fn<SceneHostProps["onDone"]>(),
    onRetry: vi.fn<SceneHostProps["onRetry"]>(),
    ...overrides,
  };
  return { props, ...render(<SceneHost {...props} />) };
}

/** Milliseconds (10 ms steps) until the host hands off a reveal or shows the none screen. */
function timeToSettle(result: CheckinResult): number {
  const { props } = mount({ result });
  for (let t = 0; t <= 6000; t += 10) {
    if (props.onReveal.mock.calls.length > 0 || screen.queryByTestId("none-screen") !== null) {
      cleanup();
      return t;
    }
    advance(10);
  }
  throw new Error("host never settled");
}

describe("SceneHost", () => {
  it("test_min_scene_play_time_2s: an instant result waits 2 s, then hands the reveal over once, unchanged", () => {
    const { props } = mount({ result: REVEAL });
    advance(2719);
    expect(props.onReveal).not.toHaveBeenCalled();
    advance(1);
    expect(props.onReveal).toHaveBeenCalledTimes(1);
    expect(props.onReveal).toHaveBeenCalledWith(REVEAL);
    advance(5000);
    expect(props.onReveal).toHaveBeenCalledTimes(1);
  });

  it("shows the none screen only after 2 s, with the message unchanged, and returns to check-in", () => {
    const { props } = mount({ result: NONE });
    advance(2719);
    expect(screen.queryByTestId("none-screen")).toBeNull();
    advance(1);
    expect(screen.getByTestId("none-screen")).toHaveTextContent(NONE_MESSAGE);
    expect(screen.queryByTestId("resting")).toBeNull();
    act(() => screen.getByRole("button", { name: "Back to check-in" }).click());
    expect(props.onDone).toHaveBeenCalledTimes(1);
    expect(props.onReveal).not.toHaveBeenCalled();
  });

  it("resolves a found and a none result at the same moment, so timing does not reveal existence", () => {
    const found = timeToSettle(REVEAL);
    const none = timeToSettle(NONE);
    expect(found).toBe(none);
    expect(found).toBeGreaterThanOrEqual(2000);
  });

  it("test_hard_timeout_12s_shows_resting: no result at 12 s shows the resting message, never none, and ignores a late result", () => {
    const { props, rerender } = mount();
    advance(11_999);
    expect(screen.queryByTestId("resting")).toBeNull();
    advance(1);
    expect(screen.getByTestId("resting")).toHaveTextContent(RESTING_MESSAGE);
    expect(screen.queryByTestId("none-screen")).toBeNull();
    act(() => screen.getByRole("button", { name: "Try again" }).click());
    expect(props.onRetry).toHaveBeenCalledTimes(1);
    rerender(<SceneHost {...props} result={REVEAL} />);
    advance(5000);
    expect(props.onReveal).not.toHaveBeenCalled();
    expect(screen.getByTestId("resting")).toBeInTheDocument();
  });

  it("shows resting for an error result and for an invalid direction, never a scene or the none screen", () => {
    const errored = mount({ result: ERROR });
    expect(screen.getByTestId("resting")).toHaveTextContent(RESTING_MESSAGE);
    expect(screen.queryByText("FIXTURE: detail")).toBeNull();
    expect(screen.queryByTestId("none-screen")).toBeNull();
    errored.unmount();

    const badDirections = [
      direction("lantern", { palette: "neon" as RevealDirection["palette"] }),
      direction("fog", { caption_id: 6 }),
      direction("garden" as SceneId),
    ];
    for (const bad of badDirections) {
      const view = mount({ direction: bad, result: NONE });
      advance(5000);
      expect(screen.getByTestId("resting")).toHaveTextContent(RESTING_MESSAGE);
      expect(view.container.querySelector("[data-palette]")).toBeNull();
      expect(screen.queryByTestId("none-screen")).toBeNull();
      view.unmount();
    }
  });

  it.each(SCENE_IDS)("test_scene_captions_from_fixed_bank_only: %s shows the manifest caption for caption_id", (scene) => {
    mount({ direction: direction(scene, { caption_id: 3 }) });
    const bank = getSceneSpec(scene).captions;
    expect(bank).toHaveLength(6);
    expect(screen.getByText(bank[3] ?? "")).toBeInTheDocument();
    for (const [index, caption] of bank.entries()) {
      if (index !== 3) expect(screen.queryByText(caption)).toBeNull();
    }
  });

  it.each(SCENE_IDS)("resolves %s on its own without any touch (no interaction gate)", (scene) => {
    const { props } = mount({ direction: direction(scene), result: REVEAL });
    advance(2719);
    expect(props.onReveal).not.toHaveBeenCalled();
    advance(1);
    expect(props.onReveal).toHaveBeenCalledWith(REVEAL);
  });

  it("test_reduced_motion_and_keyboard: with reduced motion the resolve takes 400 ms instead of 720 ms", () => {
    reduced = true;
    const { props } = mount({ result: REVEAL });
    advance(2399);
    expect(props.onReveal).not.toHaveBeenCalled();
    advance(1);
    expect(props.onReveal).toHaveBeenCalledTimes(1);
  });

  describe("input", () => {
    type User = ReturnType<typeof userEvent.setup>;
    interface Toy {
      name: RegExp;
      state: (root: HTMLElement) => string;
      pointer: (user: User, target: HTMLElement) => Promise<void>;
      keyboard: (user: User) => Promise<void>;
    }
    const attr = (name: string) => (root: HTMLElement) => root.querySelector(`[${name}]`)?.getAttribute(name) ?? "missing";
    const click = async (user: User, target: HTMLElement) => user.click(target);
    const toys: Record<SceneId, Toy> = {
      // The lantern is a press-and-hold toy, so the state is read while held.
      lantern: {
        name: /press and hold the hanging lantern/i,
        state: attr("data-holding"),
        pointer: async (user, target) => user.pointer({ keys: "[MouseLeft>]", target }),
        keyboard: async (user) => user.keyboard("[Space>]"),
      },
      fog: {
        name: /part the fog/i,
        state: attr("data-part"),
        pointer: click,
        keyboard: async (user) => user.keyboard("{Enter}"),
      },
      firefly: {
        name: /pop firefly 1/i,
        state: (root) => String((root.querySelector(".sc-hb-ff-0") as HTMLButtonElement).disabled),
        pointer: click,
        keyboard: async (user) => user.keyboard("{Enter}"),
      },
      pumpkin: {
        name: /cycle through five silly faces/i,
        state: attr("data-face"),
        pointer: click,
        keyboard: async (user) => user.keyboard(" "),
      },
    };

    it.each(SCENE_IDS)("test_reduced_motion_and_keyboard: the %s toy has an accessible name and reacts to pointer and keyboard", async (scene) => {
      vi.useRealTimers(); // user-event waits on timers, which fake timers would stall
      const toy = toys[scene];
      const user = userEvent.setup({ delay: null });

      const byPointer = mount({ direction: direction(scene) });
      const before = toy.state(byPointer.container);
      await toy.pointer(user, screen.getByRole("button", { name: toy.name }));
      expect(toy.state(byPointer.container)).not.toBe(before);
      byPointer.unmount();

      const byKeyboard = mount({ direction: direction(scene) });
      const target = screen.getByRole("button", { name: toy.name });
      target.focus();
      expect(target).toHaveFocus();
      await toy.keyboard(user);
      expect(toy.state(byKeyboard.container)).not.toBe(before);
    });
  });
});