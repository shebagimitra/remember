import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const LIBRARY = join(__dirname, "library");
const ALLOWED_KEYFRAME_PROPERTIES = new Set(["transform", "opacity", "background-position", "animation-timing-function"]);

function cssFiles(): { name: string; text: string }[] {
  return readdirSync(LIBRARY)
    .filter((name) => name.endsWith(".css"))
    .map((name) => ({ name, text: readFileSync(join(LIBRARY, name), "utf8") }));
}

function keyframeBodies(css: string): string[] {
  const bodies: string[] = [];
  const opener = /@keyframes\s+[\w-]+\s*\{/g;
  for (let match = opener.exec(css); match !== null; match = opener.exec(css)) {
    let depth = 1;
    let i = opener.lastIndex;
    while (i < css.length && depth > 0) {
      if (css[i] === "{") depth += 1;
      if (css[i] === "}") depth -= 1;
      i += 1;
    }
    bodies.push(css.slice(opener.lastIndex, i - 1));
  }
  return bodies;
}

describe("scene stylesheets", () => {
  it("step sprites with steps(), render pixelated, and animate only transform and opacity", () => {
    const files = cssFiles();
    expect(files.map((f) => f.name).sort()).toEqual([
      "SceneALantern.css",
      "SceneBFog.css",
      "SceneCFirefly.css",
      "SceneDPumpkin.css",
    ]);
    for (const { name, text } of files) {
      expect(text, `${name} uses steps()`).toMatch(/steps\(/);
      expect(text, `${name} is pixelated`).toMatch(/image-rendering:\s*pixelated/);
      const bodies = keyframeBodies(text);
      expect(bodies.length, `${name} has keyframes`).toBeGreaterThan(0);
      for (const body of bodies) {
        const properties = [...body.matchAll(/([a-z-]+)\s*:/g)].map((m) => m[1] ?? "");
        const disallowed = properties.filter((p) => !ALLOWED_KEYFRAME_PROPERTIES.has(p));
        expect(disallowed, `${name} keyframes animate only allowed properties`).toEqual([]);
      }
    }
  });
});
