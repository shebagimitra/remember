import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";
import { ApiError, SESSION_HEADER, createHttpClient } from "./api/client";

const SRC = __dirname;
const DIST = join(SRC, "..", "dist");

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === "scenes" ? [] : walk(path);
    return /\.test\.tsx?$/.test(name) ? [] : [path];
  });
}

const FORBIDDEN: Array<[string, RegExp]> = [
  ["api key literal", /\bsk-[A-Za-z0-9_-]{16,}/],
  ["key variable", /(ANTHROPIC|OPENAI|GEMINI|API)_?KEY/i],
  ["env read", /import\.meta\.env|process\.env/],
  ["model sdk", /@anthropic-ai|openai|@google\/generative/i],
  ["prompt text", /You are (a|an|the) |system prompt|index_card_prompt/i],
];

describe("client bundle invariants", () => {
  it("test_frontend_has_no_keys: sources and any built bundle hold no keys or prompt text", () => {
    const files = walk(SRC);
    if (existsSync(DIST)) files.push(...walk(DIST));
    expect(files.length).toBeGreaterThan(5);
    for (const file of files) {
      const body = readFileSync(file, "utf8");
      for (const [label, pattern] of FORBIDDEN) {
        expect(pattern.test(body), `${label} in ${relative(SRC, file)}`).toBe(false);
      }
    }
  });

  it("honors prefers-reduced-motion in styles", () => {
    const css = readFileSync(join(SRC, "styles.css"), "utf8");
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\)[\s\S]*animation: none/);
  });
});

describe("http client", () => {
  function memoryStorage() {
    const map = new Map<string, string>();
    return {
      getItem: (key: string) => map.get(key) ?? null,
      setItem: (key: string, value: string) => void map.set(key, value),
      removeItem: (key: string) => void map.delete(key),
    };
  }

  it("sends X-Session-Id after creating a session, and maps failures to ApiError", async () => {
    const seen: Array<{ path: string; header: string | null }> = [];
    const fetchImpl = (async (path: string, init: RequestInit) => {
      const headers = init.headers as Record<string, string>;
      seen.push({ path, header: headers[SESSION_HEADER] ?? null });
      const body = path === "/api/session" ? { session_id: "abc" } : { now: "2026-11-23T12:00:00Z" };
      return new Response(JSON.stringify(body), { status: 200 });
    }) as typeof fetch;
    const client = createHttpClient(fetchImpl, memoryStorage());
    await client.ensureSession();
    await client.setClock("2026-11-23T12:00:00Z");
    expect(seen).toEqual([
      { path: "/api/session", header: null },
      { path: "/api/clock", header: "abc" },
    ]);

    const failing = (async () => new Response("{}", { status: 503 })) as typeof fetch;
    await expect(createHttpClient(failing, memoryStorage()).getState()).rejects.toBeInstanceOf(ApiError);
    const offline = (async () => {
      throw new TypeError("offline");
    }) as typeof fetch;
    await expect(createHttpClient(offline, memoryStorage()).getState()).rejects.toBeInstanceOf(ApiError);
    const malformed = (async () =>
      new Response(JSON.stringify({ status: "ready", result: null }), { status: 200 })) as typeof fetch;
    await expect(createHttpClient(malformed, memoryStorage()).pollCheckin("r1")).rejects.toBeInstanceOf(ApiError);
  });
});




