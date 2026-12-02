// Mock-mode client: fixtures only, no network. Used for `?mock=1` and the vitest smoke tests.
// The chip menu is a constant of the fixture, so it cannot depend on the mock note pool.
import { ApiError } from "./client";
import type {
  ApiClient,
  AppState,
  CheckinResult,
  ChipDefinition,
  DailyPromptCard,
  InterviewStepResponse,
  RevealDirection,
} from "./types";

export const FIXTURE_CHIPS: readonly ChipDefinition[] = [
  { id: "chip_funny", label: "Something funny they said", emotional_job: "humor", default_scene: "pumpkin" },
  { id: "chip_thinking", label: "They were thinking of you", emotional_job: "thinking_of_you", default_scene: "lantern" },
  { id: "chip_memory", label: "A memory of us", emotional_job: "shared_memory", default_scene: "lantern" },
  { id: "chip_admire", label: "What they admire about you", emotional_job: "admiration", default_scene: "firefly" },
  { id: "chip_proud", label: "A time they were proud of you", emotional_job: "pride", default_scene: "firefly" },
  { id: "chip_rough_day", label: "Something for a rough day", emotional_job: "comfort", default_scene: "lantern" },
  { id: "chip_self_doubt", label: "Something for when you doubt yourself", emotional_job: "self_belief", default_scene: "fog" },
];

export const FIXTURE_START = "2026-11-23T12:00:00Z";

function fixtureState(now: string): AppState {
  return {
    people: [
      { id: "p_maya", name: "Maya", avatar_key: "maya" },
      { id: "p_sam", name: "Sam", avatar_key: "sam" },
      { id: "p_jordan", name: "Jordan", avatar_key: "jordan" },
      { id: "p_priya", name: "Priya", avatar_key: "priya" },
    ],
    relationships: [
      { sender_id: "p_sam", recipient_id: "p_maya", label: "close friend" },
      { sender_id: "p_jordan", recipient_id: "p_maya", label: "partner" },
      { sender_id: "p_priya", recipient_id: "p_maya", label: "friend" },
    ],
    now,
    chips: [...FIXTURE_CHIPS],
  };
}

export const FIXTURE_REVEAL: CheckinResult = {
  kind: "reveal",
  tier: "strong",
  framing: null,
  sender_name: "Sam",
  type: "note",
  text: "FIXTURE: note text, shown exactly as stored.",
  media_url: null,
  caption: null,
};

export const FIXTURE_NONE: CheckinResult = {
  kind: "none",
  message: "FIXTURE: nothing to share right now.",
  nudge_eligible: false,
};

export const FIXTURE_ERROR: CheckinResult = {
  kind: "error",
  code: "MODEL_TIMEOUT",
  message: "The demo is resting right now. Please try again in a moment.",
  retryable: true,
};

export type MockOutcome = "reveal" | "none" | "error" | "pending-forever";

export interface MockOptions {
  /** What a check-in resolves to. Chips and the chip menu are the same for every value. */
  outcome?: MockOutcome;
  /** Make the next call to these methods throw an ApiError, then behave normally. */
  failNext?: Array<keyof ApiClient>;
}

export interface MockClient extends ApiClient {
  readonly calls: Array<{ method: keyof ApiClient; args: unknown[] }>;
  setOutcome(outcome: MockOutcome): void;
}

const DIRECTION_FOR: Record<string, RevealDirection["scene"]> = Object.fromEntries(
  FIXTURE_CHIPS.map((chip) => [chip.id, chip.default_scene]),
);

export function createMockClient(options: MockOptions = {}): MockClient {
  let outcome: MockOutcome = options.outcome ?? "reveal";
  let now = FIXTURE_START;
  let counter = 0;
  const failures = [...(options.failNext ?? [])];
  const calls: MockClient["calls"] = [];

  function enter(method: keyof ApiClient, ...args: unknown[]): void {
    calls.push({ method, args });
    const index = failures.indexOf(method);
    if (index >= 0) {
      failures.splice(index, 1);
      throw new ApiError(503, "MODEL_TIMEOUT");
    }
  }

  function resultFor(current: MockOutcome): CheckinResult | null {
    if (current === "reveal") return FIXTURE_REVEAL;
    if (current === "none") return FIXTURE_NONE;
    if (current === "error") return FIXTURE_ERROR;
    return null;
  }

  return {
    calls,
    setOutcome(next) {
      outcome = next;
    },
    async ensureSession() {
      enter("ensureSession");
    },
    async getState() {
      enter("getState");
      return fixtureState(now);
    },
    async postCheckin(request) {
      enter("postCheckin", request);
      counter += 1;
      const scene = (request.chip_id !== null ? DIRECTION_FOR[request.chip_id] : undefined) ?? "lantern";
      return {
        result_id: `r${counter}`,
        direction: {
          scene,
          palette: "warm",
          speed: "normal",
          accessory: "none",
          ghost_mood: "shy",
          caption_id: 0,
        },
      };
    },
    async pollCheckin(resultId) {
      enter("pollCheckin", resultId);
      const result = resultFor(outcome);
      return result === null ? { status: "pending", result: null } : { status: "ready", result };
    },
    async setClock(next) {
      enter("setClock", next);
      now = next;
      return now;
    },
    async resetSandbox() {
      enter("resetSandbox");
      now = FIXTURE_START;
    },
    async nextInterviewStep(request): Promise<InterviewStepResponse> {
      enter("nextInterviewStep", request);
      const done = request.action === "stop";
      return {
        person_id: request.person_id,
        question: done ? null : "FIXTURE: what is a small moment you remember?",
        topic: done ? null : "FIXTURE: small moments",
        depth: 0,
        done,
      };
    },
    async createContribution(request) {
      enter("createContribution", request);
      counter += 1;
      return `c${counter}`;
    },
    async getDailyPrompt(senderId): Promise<DailyPromptCard> {
      enter("getDailyPrompt", senderId);
      return {
        person_id: "p_maya",
        person_name: "Maya",
        prompt_text: "FIXTURE: daily prompt text.",
        source_context_id: null,
      };
    },
  };
}

