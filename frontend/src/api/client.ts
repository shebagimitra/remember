// HTTP client for the C12 API. It holds the session id only (never a key or a prompt) and turns
// every failure into one ApiError so the UI can show the resting message and never a none screen.
import type {
  ApiClient,
  AppState,
  CheckinAccepted,
  CheckinPoll,
  CheckinResult,
  DailyPromptCard,
  InterviewStepResponse,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  constructor(status: number, code: string | null = null) {
    super("api request failed");
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export const SESSION_HEADER = "X-Session-Id";
export const SESSION_STORAGE_KEY = "remember.session_id";

type FetchLike = typeof fetch;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

const RESULT_KINDS: ReadonlySet<string> = new Set(["reveal", "none", "crisis", "error"]);

export function isCheckinResult(value: unknown): value is CheckinResult {
  return isRecord(value) && typeof value.kind === "string" && RESULT_KINDS.has(value.kind);
}

function parsePoll(body: unknown, status: number): CheckinPoll {
  if (isRecord(body) && body.status === "pending" && body.result === null) {
    return { status: "pending", result: null };
  }
  if (isRecord(body) && body.status === "ready" && isCheckinResult(body.result)) {
    return { status: "ready", result: body.result };
  }
  throw new ApiError(status);
}

async function errorCode(response: Response): Promise<string | null> {
  try {
    const body = (await response.json()) as unknown;
    return isRecord(body) && typeof body.code === "string" ? body.code : null;
  } catch {
    return null;
  }
}

export function createHttpClient(
  fetchImpl: FetchLike = (...args) => fetch(...args),
  storage: Pick<Storage, "getItem" | "setItem" | "removeItem"> = sessionStorage,
): ApiClient {
  async function send(method: string, path: string, body?: unknown): Promise<unknown> {
    const headers: Record<string, string> = {};
    const sessionId = storage.getItem(SESSION_STORAGE_KEY);
    if (sessionId !== null) headers[SESSION_HEADER] = sessionId;
    const init: RequestInit = { method, headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    let response: Response;
    try {
      response = await fetchImpl(path, init);
    } catch {
      throw new ApiError(0);
    }
    if (!response.ok) throw new ApiError(response.status, await errorCode(response));
    try {
      return (await response.json()) as unknown;
    } catch {
      throw new ApiError(response.status);
    }
  }

  async function createSession(): Promise<void> {
    const body = await send("POST", "/api/session");
    if (!isRecord(body) || typeof body.session_id !== "string") throw new ApiError(0);
    storage.setItem(SESSION_STORAGE_KEY, body.session_id);
  }

  async function guarded(method: string, path: string, body?: unknown): Promise<unknown> {
    try {
      return await send(method, path, body);
    } catch (error) {
      if (error instanceof ApiError && error.code === "SANDBOX_NOT_FOUND") {
        // The sandbox expired or never existed: start a fresh one once, then retry the call.
        storage.removeItem(SESSION_STORAGE_KEY);
        await createSession();
        return send(method, path, body);
      }
      throw error;
    }
  }

  return {
    async ensureSession() {
      if (storage.getItem(SESSION_STORAGE_KEY) === null) await createSession();
    },
    async getState() {
      return (await guarded("GET", "/api/state")) as AppState;
    },
    async postCheckin(request) {
      return (await guarded("POST", "/api/checkins", request)) as CheckinAccepted;
    },
    async pollCheckin(resultId) {
      const body = await guarded("GET", `/api/checkins/${encodeURIComponent(resultId)}`);
      return parsePoll(body, 200);
    },
    async setClock(now) {
      const body = await guarded("POST", "/api/clock", { now });
      if (!isRecord(body) || typeof body.now !== "string") throw new ApiError(0);
      return body.now;
    },
    async resetSandbox() {
      await guarded("POST", "/api/sandbox/reset");
    },
    async nextInterviewStep(request) {
      return (await guarded("POST", "/api/interview/next", request)) as InterviewStepResponse;
    },
    async createContribution(request) {
      const body = await guarded("POST", "/api/contributions", request);
      if (!isRecord(body) || typeof body.contribution_id !== "string") throw new ApiError(0);
      return body.contribution_id;
    },
    async getDailyPrompt(senderId) {
      const query = `sender_id=${encodeURIComponent(senderId)}`;
      return (await guarded("GET", `/api/prompts/today?${query}`)) as DailyPromptCard;
    },
  };
}

