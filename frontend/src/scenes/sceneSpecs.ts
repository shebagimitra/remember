// Scene menu for the frontend: assets/scenes/scenes.json (the file the backend also loads)
// merged with the vocab lists the builder scenes validate against.
import manifest from "../../../assets/scenes/scenes.json";
import type {
  AccessoryId,
  GhostMoodId,
  PaletteId,
  RevealDirection,
  SceneId,
  SpeedId,
} from "../api/types";

export const SCENE_IDS: readonly SceneId[] = ["lantern", "fog", "firefly", "pumpkin"];
export const SPEEDS: readonly SpeedId[] = ["slow", "normal", "lively"];
export const GHOST_MOODS: readonly GhostMoodId[] = ["sleepy", "shy", "cheerful", "cheeky"];
export const ACCESSORIES: readonly AccessoryId[] = [
  "none",
  "scarf",
  "party_hat",
  "bandage_cap",
  "tiny_cape",
];
export const CAPTIONS_PER_SCENE = 6;

export interface SceneSpec {
  id: SceneId;
  palettes: PaletteId[];
  captions: string[];
  assets: string[];
  speeds: SpeedId[];
  ghost_moods: GhostMoodId[];
  accessories: AccessoryId[];
}

function buildSpecs(): SceneSpec[] {
  const specs: SceneSpec[] = [];
  for (const entry of manifest.scenes) {
    if (!SCENE_IDS.includes(entry.id as SceneId)) {
      throw new Error(`scenes.json has unknown scene id ${entry.id}`);
    }
    if (entry.captions.length !== CAPTIONS_PER_SCENE) {
      throw new Error(`scenes.json scene ${entry.id} must have ${CAPTIONS_PER_SCENE} captions`);
    }
    specs.push({
      id: entry.id as SceneId,
      palettes: entry.palettes as PaletteId[],
      captions: entry.captions,
      assets: entry.assets,
      speeds: [...SPEEDS],
      ghost_moods: [...GHOST_MOODS],
      accessories: [...ACCESSORIES],
    });
  }
  if (specs.length !== SCENE_IDS.length || new Set(specs.map((s) => s.id)).size !== SCENE_IDS.length) {
    throw new Error("scenes.json must list each scene exactly once");
  }
  return specs;
}

const specs = buildSpecs();

export function getSceneSpec(id: SceneId): SceneSpec {
  const spec = specs.find((candidate) => candidate.id === id);
  if (spec === undefined) throw new Error(`no scene spec for ${id}`);
  return spec;
}

export interface DirectionError {
  code: "INVALID_REVEAL_DIRECTION";
  field: string;
}

export type DirectionCheck = { ok: true; value: RevealDirection } | { ok: false; error: DirectionError };

/** Invalid model output is a typed error, never a silent default scene. */
export function validateDirection(direction: unknown): DirectionCheck {
  const fail = (field: string): DirectionCheck => ({
    ok: false,
    error: { code: "INVALID_REVEAL_DIRECTION", field },
  });
  if (typeof direction !== "object" || direction === null) return fail("root");
  const d = direction as Record<string, unknown>;
  const spec = SCENE_IDS.includes(d["scene"] as SceneId) ? getSceneSpec(d["scene"] as SceneId) : null;
  if (spec === null) return fail("scene");
  if (!spec.palettes.includes(d["palette"] as PaletteId)) return fail("palette");
  if (!spec.speeds.includes(d["speed"] as SpeedId)) return fail("speed");
  if (!spec.accessories.includes(d["accessory"] as AccessoryId)) return fail("accessory");
  if (!spec.ghost_moods.includes(d["ghost_mood"] as GhostMoodId)) return fail("ghost_mood");
  const captionId = d["caption_id"];
  if (!Number.isInteger(captionId) || (captionId as number) < 0 || (captionId as number) >= spec.captions.length) {
    return fail("caption_id");
  }
  return { ok: true, value: d as unknown as RevealDirection };
}

// Default export in the shape the builder scenes read: { scenes: [spec, ...] }.
export default { scenes: specs };
