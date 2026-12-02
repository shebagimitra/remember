// Wire types mirroring backend/app/contracts (C1) and backend/app/api/schemas.py (C12).
// Display-only: the client never builds model prompts or decides what is revealed.

export const RESTING_MESSAGE = "The demo is resting right now. Please try again in a moment.";

export type SceneId = "lantern" | "fog" | "firefly" | "pumpkin";
export type PaletteId = "warm" | "cool" | "bright";
export type SpeedId = "slow" | "normal" | "lively";
export type AccessoryId = "none" | "scarf" | "party_hat" | "bandage_cap" | "tiny_cape";
export type GhostMoodId = "sleepy" | "shy" | "cheerful" | "cheeky";

export interface RevealDirection {
  scene: SceneId;
  palette: PaletteId;
  speed: SpeedId;
  accessory: AccessoryId;
  ghost_mood: GhostMoodId;
  caption_id: number;
}

export interface Person {
  id: string;
  name: string;
  avatar_key: string | null;
}

export interface Relationship {
  sender_id: string;
  recipient_id: string;
  label: string;
}

export interface ChipDefinition {
  id: string;
  label: string;
  emotional_job: string;
  default_scene: SceneId;
}

export interface AppState {
  people: Person[];
  relationships: Relationship[];
  now: string;
  chips: ChipDefinition[];
}

export interface CheckinRequest {
  recipient_id: string;
  text: string | null;
  chip_id: string | null;
  person_filter_id: string | null;
}

export interface CheckinAccepted {
  result_id: string;
  direction: RevealDirection;
}

export interface RevealPayload {
  kind: "reveal";
  tier: "strong" | "near";
  framing: string | null;
  sender_name: string;
  type: "note" | "photo" | "voice" | "memory" | "event_note";
  text: string;
  media_url: string | null;
  caption: string | null;
}

export interface NonePayload {
  kind: "none";
  message: string;
  nudge_eligible: boolean;
}

export interface CrisisPayload {
  kind: "crisis";
  message: string;
}

export interface ErrorPayload {
  kind: "error";
  code: string;
  message: string;
  retryable: boolean;
}

export type CheckinResult = RevealPayload | NonePayload | CrisisPayload | ErrorPayload;

export type CheckinPoll =
  | { status: "pending"; result: null }
  | { status: "ready"; result: CheckinResult };

export interface ContributionCreate {
  sender_id: string;
  recipient_id: string;
  type: "note";
  text: string;
  media_path: null;
  caption: null;
  event_id: null;
  unlock_at: null;
}

export type InterviewAction = "answer" | "skip" | "stop";

export interface InterviewStepRequest {
  person_id: string;
  action: InterviewAction;
  answer_text: string | null;
}

export interface InterviewStepResponse {
  person_id: string;
  question: string | null;
  topic: string | null;
  depth: number;
  done: boolean;
}

export interface DailyPromptCard {
  person_id: string;
  person_name: string;
  prompt_text: string;
  source_context_id: string | null;
}

export interface ApiClient {
  ensureSession(): Promise<void>;
  getState(): Promise<AppState>;
  postCheckin(request: CheckinRequest): Promise<CheckinAccepted>;
  pollCheckin(resultId: string): Promise<CheckinPoll>;
  setClock(now: string): Promise<string>;
  resetSandbox(): Promise<void>;
  nextInterviewStep(request: InterviewStepRequest): Promise<InterviewStepResponse>;
  createContribution(request: ContributionCreate): Promise<string>;
  getDailyPrompt(senderId: string): Promise<DailyPromptCard>;
}
