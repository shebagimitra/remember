# Buffer Scenes Spec (v1 draft)

> **Purpose of this document:** a self-contained spec for the short, pixel-style, interactive screens shown while the app works out which friend's note to reveal. It can be handed to an external sprite/animation tool or agent, and to the coding agent that builds the frontend.
>
> Status tags: **[AGREED]** confirmed by the builder; **[PROPOSED]** suggested, awaiting confirmation. Everything here is **[PROPOSED]** unless noted.
> Last updated: November 23, 2026.

---

## 1. What these screens are

When a recipient submits a check-in (for example, "I froze halfway through my presentation"), the app takes about 1 to 4 seconds to read the intent, filter candidates, and choose a note. Instead of a spinner, the recipient sees a **short pixel-art scene** they can poke at. When the answer is ready, the scene **resolves** into the reveal of the friend's actual note.

- There are **4 scenes**, each tied to a mood.
- The model **chooses** which scene to play (from the fixed menu below) based on the check-in's intent. Nothing is generated freehand.
- **[AGREED direction]** Scenes are lightweight, pixel-style, cute-spooky (Halloween), interactive, and personalized to the query's mood.

## 2. Where it sits in the flow

1. Recipient submits a check-in.
2. **Intent reading** (fast model call) returns an intent card, **and the scene choice** (see section 5). The scene starts immediately, about 0.5 to 1 second after submit.
3. Meanwhile, in parallel: eligibility, filtering, and the fit step run.
4. When the decision is ready **and** the scene has played for at least **2 seconds**, the scene **resolves** (see section 6) and the reveal appears.

Important: the scene starts *before* the decision is known, so its choice depends only on the intent card. The decision only picks the **resolve variant** (found vs. nothing found).

## 3. Hard rules

1. **Never reveal counts or existence.** No text, animation, or sprite may suggest how many notes exist, whether any exist, or that "a search" is happening over the friend's notes. The scene must look identical in its first moments whether or not there is a match.
2. **No free-text from the model on screen.** Captions come from a fixed caption bank (section 4), chosen by id.
3. **Never quote or echo the user's check-in** in the scene (no words from what they typed).
4. **App voice only.** Captions are the app's voice, never a friend's.
5. **No sound by default.** Audio, if added later, is muted until the user opts in.
6. The resolve for **no match** must feel gentle and neutral, never like failure or rejection.

## 4. The scene library

Every scene has: a background, 1 to 3 sprites, an **idle** animation (loops), a **reaction** interaction (the toy), a **resolve** transition, and a **caption bank**.

### Scene A: "The Lantern" (comfort; tired, low, drained days)

- **Look:** a dark, quiet room; a single hanging lantern in the center; a tiny sleepy ghost sitting below it.
- **Idle:** the flame flickers softly (2 frames); the ghost sways slightly.
- **Toy:** **press and hold** the lantern: the flame grows and warms the room (palette brightens in 3 steps); release and it settles. The ghost perks up while held.
- **Resolve (found):** the flame flares gold, the room fills with warm light, and the lantern's glow expands into the reveal card.
- **Resolve (nothing found):** the flame settles to a calm steady glow and the ghost waves; the screen fades gently into the none message.
- **Captions:** "Lighting the lantern" / "Warming up the room" / "Just a moment" / "Taking it slow" / "Settling in" / "Almost there"

### Scene B: "The Fog" (reassurance; embarrassment, anxiety, "I messed up")

- **Look:** a small moonlit graveyard path with drifting fog and tiny tombstones; a shy ghost peeking from behind one.
- **Idle:** fog drifts slowly (looping 2-layer parallax); the ghost occasionally peeks and hides.
- **Toy:** **tap or drag** to part the fog; small things appear (a tiny flower on a tombstone, a bat, a pumpkin) and the ghost comes out a little more each time.
- **Resolve (found):** the fog clears fully, moonlight widens, and the ghost steps forward into the reveal.
- **Resolve (nothing found):** the fog thins slightly and the ghost gives a small wave, then fades into the none message.
- **Captions:** "Parting the fog" / "Easy does it" / "Nothing to rush" / "Clearing the path" / "Moonlight's coming" / "Almost there"

### Scene C: "The Firefly Burst" (celebration; proud, relieved, "it went well")

- **Look:** a night sky over a small pumpkin patch; fireflies drifting; a ghost in a tiny party hat.
- **Idle:** fireflies float and blink (3 frames); pumpkins bob slightly.
- **Toy:** **tap fireflies or pumpkins** to pop them into tiny confetti pixels; the ghost cheers (2 frames).
- **Resolve (found):** all remaining fireflies converge into a bright burst that becomes the reveal.
- **Resolve (nothing found):** the fireflies settle into a gentle glow and the ghost tips its hat; fade into the none message.
- **Captions:** "Gathering fireflies" / "Something to celebrate" / "Lighting up the patch" / "Pumpkins on parade" / "Almost there" / "One sec"

### Scene D: "The Pumpkin" (playful; funny requests, light moods, and the default for unclear intent)

- **Look:** one big pixel pumpkin on a dark table with a candle; a tiny ghost mailman holding a sealed envelope.
- **Idle:** the candle flickers; the pumpkin's face blinks.
- **Toy:** **tap the pumpkin** to cycle through silly faces (smile, grin, wink, shocked, tongue out); tap the ghost and it does a little spin and a hop.
- **Resolve (found):** the ghost hops, the envelope seal glows, and the envelope opens into the reveal.
- **Resolve (nothing found):** the ghost shrugs, tucks the envelope away, and gives a thumbs-up; fade into the none message.
- **Captions:** "Delivering a letter" / "Pumpkin on duty" / "Candle's lit" / "Hold that thought" / "Almost there" / "Just a sec"

## 5. Personalization (all values from fixed menus)

The intent reading step returns a **RevealDirection** alongside the intent card:

```json
{
  "scene": "lantern | fog | firefly | pumpkin",
  "palette": "warm | cool | bright",
  "speed": "slow | normal | lively",
  "accessory": "none | scarf | party_hat | bandage_cap | tiny_cape",
  "ghost_mood": "sleepy | shy | cheerful | cheeky",
  "caption_id": 0
}
```

### Mood-to-scene guide

| Intent (from the check-in) | Scene | Palette | Speed | Ghost mood |
|---|---|---|---|---|
| Tired, drained, low, rough day | Lantern | warm | slow | sleepy |
| Embarrassed, anxious, "I messed up", self-doubt | Fog | cool | slow | shy |
| Proud, relieved, celebrating | Firefly | bright | lively | cheerful |
| Wants something funny or light, or unclear | Pumpkin | bright | normal | cheeky |
| Anything the model can't classify | Pumpkin | bright | normal | cheeky |

- **Accessory** is cosmetic personalization (for example: scarf for tired or cold-feeling days, party hat for celebration, bandage cap for "I messed up"). It is a small sprite overlay on the ghost.
- **Caption** is picked by id from the scene's bank; no free text.
- **Invalid model output:** treated as a **typed error** (see section 6), never silently replaced by a default scene.

## 6. Timing and states

State machine: `idle -> playing -> resolving -> revealed`

| Rule | Value |
|---|---|
| Scene starts | As soon as the RevealDirection is available (target under 1 s after submit) |
| Minimum play time | **2 seconds** (prevents a jarring flash when the answer is instant) |
| Resolve transition length | **600 to 800 ms** |
| "Taking a while" state | After **6 s**, the ghost does a patient idle loop (no extra text, no counts) |
| Hard timeout | After **12 s**, show the friendly "demo is resting" state with a retry (never the none message, which would be a silent wrong answer) |
| Interaction mid-play | If the user is mid-interaction when the answer is ready, finish the current tap animation (max 300 ms), then resolve |
| Reduced motion | If `prefers-reduced-motion` is set: show a static frame, one simple tap reaction, and a 400 ms cross-fade |

## 7. Technical constraints

- **Performance budget:** each scene's assets under about **60 KB**; all four under about **250 KB** total. Animate only `transform` and `opacity` (plus sprite frame stepping). Target 60 fps on a mid-range phone.
- **Format:** PNG sprite sheets animated with CSS `steps()`, or small inline SVG pixel grids. Avoid very large per-pixel `box-shadow` CSS.
- **Sprite size:** 16x16 or 32x32 pixel sprites; background layers as small repeating tiles or low-resolution images scaled with `image-rendering: pixelated`.
- **Palette:** about **8 colors** per scene; 3 palette variants (warm, cool, bright) per scene, ideally by swapping CSS variables rather than separate images.
- **Input:** pointer events (mouse and touch) plus keyboard (Enter or Space triggers the toy). Interactive elements need accessible names. UI SDK behaviors may be used for the press/hold and keyboard handling.
- **Preloading:** load all four scenes' assets after the app first renders, so the scene starts with no visible load.
- **Licensing:** assets must be **original or permissively licensed** (public repo, open source); no copyrighted characters or IP.
- **Manifest:** a `scenes.json` describing each scene's id, sprites, frame counts, palette variants, accessories, and caption bank, which is the menu the model picks from.

## 8. Asset checklist

| Asset | Frames | Used in |
|---|---|---|
| Ghost base (4 mood variants: sleepy, shy, cheerful, cheeky) | 2 idle + 2 reaction each | All scenes |
| Accessory overlays (scarf, party hat, bandage cap, tiny cape) | 1 to 2 each | All scenes |
| Lantern + flame | 2 (flame), 3 brightness steps | A |
| Room background | 1 (3 palette variants) | A |
| Fog layers (2) | 1 each (scrolling) | B |
| Graveyard tiles, tombstones, flower, bat | 1 to 2 each | B |
| Night sky + pumpkin patch background | 1 | C |
| Fireflies | 3-frame blink | C |
| Confetti pixels | 3-frame pop | C |
| Pumpkin (5 faces) | 5 | D |
| Candle + table background | 2 (flame) | D |
| Envelope (closed, glowing, open) | 3 | D |

**Minimum viable set if time is short:** ghost (one mood, two accessories), Scenes A and C only, with Scene D reused as the fallback.

## 9. Acceptance criteria (testable)

1. A scene appears within 1 second of submitting a check-in, and loads with no visible asset pop-in.
2. A scene plays for at least 2 seconds even when the answer is instant.
3. The same check-in text yields a valid scene from the menu; invalid output produces a typed error and the "demo is resting" state, never a silent default.
4. No caption, sprite, or animation conveys a count or hints whether a match exists before resolve.
5. The no-match resolve differs from the found resolve but is gentle in tone.
6. Each scene has at least one working interaction usable by mouse, touch, and keyboard.
7. Reduced-motion users get a working, static-frame version.
8. Total scene assets stay under the size budget in section 7.

## 10. Out of scope (for now)

- Sound and music.
- Scenes generated by the model or personalized beyond the fixed menu.
- More than 4 scenes, seasonal variants, or user-created scenes.

---

## 11. How the assets are delivered to the build

- **Where they go:** `assets/scenes/<scene>/` (sprite sheets and backgrounds) and **`assets/scenes/scenes.json`**, the manifest listing each scene's id, sprites, frame counts, palette variants, accessories, interactions, and caption bank. The manifest is the menu the scene director chooses from.
- **Build with placeholders first.** The scene component (C16) is built and tested against **placeholder fixtures** (flat-color squares and a valid manifest), so real art never blocks the build. Swap the real assets in afterward, with the same file names.
- **Checked by code:** `scripts/check_assets.py` (run by `python scripts/verify.py`) confirms the manifest validates against its schema, every referenced file exists, the size budget in section 7 holds (each scene about 60 KB, all four about 250 KB), each scene has its three palette variants, and the manifest's scene ids match the allowed values in the scene-direction contract (one source of truth).
- **Who makes the art:** you (or an external tool). Agents build the engine, not the art.
