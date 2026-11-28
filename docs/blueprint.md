# Blueprint: Remember (words left for later, opened when they fit)

> **How to use this document.** This is the single source of truth for the product idea, written so any LLM, agent, or person can read it cold and understand the concept, the technical architecture, the demo, the hackathon context, and what has and hasn't been decided. An agent should be able to build the project from this document plus the companion files.
>
> **Status tags used throughout:**
> - **[AGREED]**: the builder has explicitly confirmed this.
> - **[PROPOSED]**: suggested during discussion, not yet confirmed.
> - **[PENDING]**: the builder owes an input (content, assets, a decision).
> - **[OPEN]**: undecided; needs discussion.
> - **[POST-MVP]**: deliberately deferred.
>
> **Build rule [AGREED]:** the initial build contains only things that are *critical or innovative*, never "nice to have" or "for show."
>
> **Companion files:** `kiro_guide.md` (how Kiro works), `scenes_spec.md` (the buffer-scene spec), `modular_build_framework_v3.md` (the build process), and `final_kiro_guide.md` (how the Kiro build is set up and run). **Precedence:** where `final_kiro_guide.md` and this file conflict, that guide wins on process and tooling, and this file wins on product behavior.
>
> Last updated: November 23, 2026. About **11 days** remain before the deadline.
>
> **Project name: Remember [AGREED, working name].** Check for existing products and trademarks before the submission. Other candidates discussed earlier: Afterglow, Missive, Keepsake, Whisper, and "There".

---

## 1. One-paragraph summary

A private app where people leave the people they love (friends, family, partners) thoughtful messages, photos, voice recordings, and memories **in advance**. Later, when someone has a hard, dull, or happy moment and describes it, the app finds the contribution from someone who cares about them that **fits that moment** and reveals it, with the sender's original words attributed to them, after a short, playful, pixel-style animated scene. The AI helps *senders* find something specific to say, and helps *recipients* receive the right words at the right time. The words, recordings, and memories always come from the real people in the relationship; the AI never writes or speaks as them.

**Demo theme [AGREED]:** *caring for people more this year.* Friends, family, and romantic partners are all in scope; what matters is showing that we can be there more for someone.

**Product promise:** *Someone saves something they mean. You discover it when it means something to you.*

**Intended emotional payoff:** the feeling that someone who knows you saw something in you that you'd forgotten, or never realized they'd noticed.

---

## 2. The problem

### 2.1 Primary: hard moments when the right person can't be there **[AGREED]**

People have difficult moments: a hard day after work, a dull and flat day, a particular moment when they need to hear exactly the right thing. Even people with great friends and family can't always have them available at that moment. **That doesn't make them the wrong people.** Nobody can be everywhere at once. The gap is *timing*, and this app closes it by calling up what someone already wrote, in their own words, at the moment it's needed.

### 2.2 Secondary: care that arrives too early to be delivered **[AGREED]**

People often have something meaningful to say about someone they love when they're reminded of a shared memory or notice a quality they admire. But that person may need to hear those words weeks later, at a moment the sender couldn't predict. The app lets people put that care into words while it's on their mind.

**Positioning care [PROPOSED]:** the pitch should say the app *carries real care* to the right moment, not that it replaces people or acts as an AI companion. The words are real, and the person who wrote them is the one speaking.

---

## 3. Core concept in plain terms

1. **A sender** answers friendly, step-by-step prompts about someone they care about. Each answer is a contribution (a note, a photo with explanation, a voice recording, a memory, or a message for an upcoming event).
2. **The recipient** later tells the app what happened or how they feel (a "check-in"), taps a request chip ("something funny"), or an event date arrives.
3. The app narrows down which contributions are *allowed* (eligibility), reads the check-in into a small structured "intent card," filters candidates using each contribution's "index card," and a lightweight model picks the one that *fits best* (or none).
4. A short pixel-style animated scene plays, keeping the recipient engaged while the answer loads, then the sender's actual words, photo, or recording is revealed with attribution. The date it was written is hidden by default and shown only when the recipient taps for it.

Everyone can give and receive.

---

## 4. Glossary

| Term | Meaning |
|---|---|
| **Contribution / note** | One thing someone leaves: a note, voice recording, photo with explanation, or memory. |
| **Sender / Recipient** | Sender writes a contribution; recipient receives it. Every user is both, toward each person they care about. |
| **Check-in** | The recipient's own description of what happened or how they feel, in their own words; also the trigger for a contextual reveal. |
| **Chip** | A one-tap request (e.g. "something funny they said") that acts as a pre-written check-in. |
| **Contextual reveal** | A reveal started by a check-in or chip; the app picks the best-fitting contribution. |
| **Scheduled / event-based reveal** | A reveal triggered by a date, time passing, or the recipient saying an anticipated event is over. |
| **Harness** | Everything around the model that shapes and checks its job: index cards, intent cards, eligibility, filtering, prompt design, controlled vocabularies, structured outputs with fixed options, tone check, scene director, fallbacks, hard rules, and the eval loop. *Not* the harness: the model itself and the UI. |
| **Eligibility layer** | Ordinary application code (no AI) deciding which contributions are *allowed* to be considered for this recipient right now. |
| **Index card** | A small private summary the AI writes *when a contribution is saved*: what it is, the emotional jobs it does, when it suits and doesn't, its tone, and whether it's reveal-safe. Used to filter quickly. |
| **Intent card** | A small structured reading of the recipient's check-in: feeling, event, tone wanted, person mentioned, preference. Produced at query time. |
| **Fit layer** | The model's job: read the full text of the filtered candidates and choose the best fit, or decline. |
| **No strong match / none** | A valid, expected output: the matcher declines rather than force a poor match. |
| **Scene director** | The part of the intent step that picks a buffer scene and its parameters from fixed menus. |
| **Demo clock** | A control that fast-forwards the app's "current date" so scheduled reveals can be shown without waiting. |
| **Sandbox** | A per-visitor copy of the seeded demo database so each judge starts from the same state and their changes stay separate. |
| **Eval** | A fixed set of test scenarios with acceptable answers, used to score the matcher (a quiz for the AI feature). |
| **Property-based testing (PBT)** | A testing method that states a rule that must *always* hold and lets a tool try thousands of random cases to break it. Used for eligibility and the no-leak rule. |

---

## 5. Product behavior

### 5.1 Starting off: "+ Add new person" then an interview **[AGREED]**

- Adding a person needs **only a name**.
- Then an optional, step-by-step **interview** asks about that person. Example chain: *"How did you meet this person? Describe it in detail." → "What was your first impression of them, and what kind of person did you think they were?" → "Did anything about that perception change?"*
- Each step offers: **write your own answer**, **stop for now**, and **skip this question**. Progress is saved.
- The AI **asks, and never drafts the answer** for the sender.
- People answer questions about each other, so the database starts with real information about both sides.
- Topic list the interview can walk **[PROPOSED]**: how you met, first impression, a time they showed up for you, what they're like when stressed, an inside joke, what you admire, what they'd need to hear on a bad day. Each topic can spawn 1 to 3 follow-ups building on earlier answers, with a depth cap.

### 5.2 Prompt bank **[AGREED]**

Original prompts: What would you tell them after a difficult day? What would you say if they had something worth celebrating? When did you feel especially good being around them? What's a detail you appreciate about them that they probably don't realize is special? Is there an upcoming event you'd like to leave a message for?

Prompts used for the demo cache (11):
1. A time they made you laugh until it hurt
2. Something they do that you've never told them you love
3. A moment you were proud of them
4. What you'd say before a big day for them
5. Something you wish they knew about how they come across
6. A trip, place, or night you both remember
7. What you'd tell them when they doubt themselves
8. A small thing they did that meant a lot
9. Their best piece of advice to you
10. An inside joke
11. Do you have any secrets or anything on your chest you'd want to tell them?

### 5.3 Making it easy to answer

Some people have a meaningful memory but find broad questions hard. They can start with a photo or a short response; the AI asks a **specific follow-up** (e.g. *"What did they do that made this day stick with you?"* or *"Why did you choose this photo?"*) to help them recall details in their own words. For voice or instrumental pieces, a follow-up like *"What do you want them to feel when they hear this?"* gives a caption the matcher can use.

### 5.4 Daily prompt cards **[AGREED]**

An **in-app "today's small prompt" card** per person, personalized from what the *sender* already wrote or knows (e.g. "Sarah mentioned her interview is Friday. Want to leave her something for after?"). One tap, easy to answer with a photo, no streaks or guilt. **Rule:** prompts may use what the sender knows, **never the recipient's private check-ins.** This is the lowest-priority item inside the MVP (build last). Real push notifications and scheduling are **[POST-MVP]**.

### 5.5 Sharing model: everything is shareable by default **[AGREED]**

There is **no per-answer shareable/private choice.** Every answer is potentially shareable; the AI decides how it gets used: good matches are **revealed**; answers with weak match potential are used only as **private context**; irrelevant ones are not used.

Safeguards that add no user decisions:
1. **One upfront line, shown once:** *"What you write may be shown to them, so write it as something you'd be glad for them to read."*
2. **Reveal-safe flag:** the AI judges, when writing the index card, whether an answer is suitable to show its subject. Critical or sensitive answers are used only as private context.
3. **Hard rule:** private context may shape *which* note is picked or what follow-up is asked, but is **never quoted or paraphrased** in anything the other person sees.

Deleting contributions is **[POST-MVP]**.

### 5.6 Hidden note counts **[AGREED]**

Nobody ever sees how many notes someone has left for them. They only receive things in response to their own check-ins or chip taps. See section 7.7.

### 5.7 Frequency and cold start

Contribution frequency (daily or otherwise) is **[OPEN]**. A new user with an empty collection has an empty experience, as on any social product; this is acceptable **[AGREED]**. The demo uses seeded data.

---

## 6. How a recipient asks, and how a message arrives

### 6.1 Searching across everyone **[AGREED]**

A recipient's query runs across **all notes addressed to them, from every sender** ("Sam wrote this for you"). A person filter ("something from Sam") narrows it. The data model supports many senders from day one. The MVP UI shows **one sender at a time** in the sender pane (an "acting as" switcher) **[PROPOSED]**.

### 6.2 Query types

| Query type | Example | How it works |
|---|---|---|
| **Feeling-led** | "I had a horrible day" | Intent card reads the situation, then filter and fit |
| **Person-led** | "Something from Sam", "Is there something he left for me?" | Eligibility narrows to that sender |
| **Flavor-led** | "Something funny from Priya" | Person filter plus tone via index cards |
| **Event-led** | "The interview's over" | Event filter, then outcome-based fit |
| **Chip** | Tap "Something funny they said" | A pre-written intent card runs through the same pipeline |

**Principle [AGREED]:** a request like "what would Sam say, something funny" is handled as **retrieval of Sam's real words**, never as AI generating words in Sam's voice.

### 6.3 Request chips **[AGREED, now MVP]**

One-tap requests beneath the check-in box. **Design decision [PROPOSED]:** to keep the hidden-count rule intact (zero notes and some notes must look identical), the chips are a **fixed, always-visible menu**, *not* generated from what exists. Tapping a chip with no eligible note returns the same simple none-message as any miss.

| Chip label | Maps to emotional job | Default scene |
|---|---|---|
| Something funny they said | `humor` | Pumpkin |
| They were thinking of you | `thinking_of_you` | Lantern |
| A memory of us | `shared_memory` | Lantern |
| What they admire about you | `admiration` | Firefly |
| A time they were proud of you | `pride` | Firefly |
| Something for a rough day | `comfort` | Lantern |
| Something for when you doubt yourself | `self_belief` | Fog |

Chips can combine with a person filter. Each chip is a pre-written intent card (no model call needed to read intent), so chip taps are the fastest path through the pipeline.

### 6.4 Delivery modes

| Delivery mode | What starts it | How the contribution is chosen |
|---|---|---|
| **Contextual reveal** | The recipient describes a moment or taps a chip. | The harness chooses an eligible contribution. |
| **Scheduled / event-based reveal** | A date arrives, a chosen time passes, or the recipient says an anticipated event is over. | A birthday message uses the date directly. An event with several prepared messages uses the recipient's check-in to choose. |

**MVP [AGREED]:** the contextual reveal appears **instantly** after the check-in (after the buffer scene). Scheduled reveals use the **demo clock** rather than real waiting.

---

## 7. The harness: the technical heart **[AGREED direction]**

**Thesis:** a thoughtfully designed harness lets a *smaller, lightweight* model make better decisions in a narrowly defined task, because the model's job is small and well-structured. Tagline direction: *"If you care for your agent (give it a well-thought, robust harness), it will help you care for more people."*

### 7.1 The pipeline

| # | Step | Done by |
|---|---|---|
| 0 | **Write-time enrichment:** when a contribution is saved, write its index card. For photos and audio, also produce a text summary or transcript. | Model (once, at save time) |
| 1 | **Intent reading + scene direction:** turn the check-in into an intent card (including a crisis flag) **and** return the buffer scene choice. The scene starts right away. (Skipped for chips: the intent card is pre-written.) | Model (small call) |
| 2 | **Eligibility:** who it was written for, is it unlocked (given the demo clock's `now`), is it reveal-safe, event match. | Application code |
| 3 | **Filter:** compare the intent card to index cards, narrowing to roughly 5 to 8 candidates; widen if too few or intent is ambiguous. | Application code |
| 4 | **Fit and decision:** read the **full text** of the candidates; return a decision. | Model |
| 5 | **Resolve and reveal:** the scene resolves (found vs. nothing found), then the note appears with attribution and written date. | Application code / UI |

Eligibility (step 2) runs in parallel with the intent call (step 1), since it doesn't depend on it. **Labels narrow; the model decides [AGREED]:** index cards filter, and the final choice is made by the model reading the real candidate messages.

### 7.2 Why this design

- The model only ever sees the **filtered shortlist**, so it *cannot* leak a note it wasn't allowed to show.
- Heavy thinking happens once, at **write time**, so the instant decision at query time is easier.
- Eligibility has clear invariants (tested with PBT). Fit is judgment (tested with the eval).

### 7.3 Decision tiers

| Tier | Meaning | MVP? |
|---|---|---|
| **Strong match** | Reveal it. | Yes |
| **None** | A simple, gentle none-message (see 7.4). | Yes |
| **Near match** | Reveal an average-fit note only if it passes a **tone check** against what the recipient expressed; honest framing ("This wasn't written for today, but [Name] left it for you"); a mood-matched scene. | **[PROPOSED] stretch** |

### 7.4 None messages **[PROPOSED]**

The none-message depends **only on the intent card, never on the note pool**, so it can't leak existence or counts:

- **Default:** "[Name] hasn't written something about this yet, but they might soon. Try again tomorrow."
- **When the recipient asked for space (intent preference = space):** "Take all the space you need. We'll be here whenever you want to come back." (No mention of anyone having written anything.)

Gentle tone always. Never wording that implies how many notes exist or whether any exist.

### 7.5 Request-a-note nudge **[AGREED]**

When nothing fits, the sender can be nudged with a specific, inviting, never-pressuring prompt, e.g. *"What would you say to Maya on a rough day at work?"* The nudge states only a **topic-level abstraction** of what the recipient looked for, never event-level detail from their check-in, and the app shows **one upfront line** (*"If nothing fits, we may let them know, in general terms, that you looked"*) rather than a per-use tap. When the recipient asked for space, **no nudge is sent.**

### 7.6 Hard cases

Close cases are the real engineering challenge: mixed feelings, uncertain reference to another person, wrong-tone notes, several plausible notes, and the breakup rows of the eval (section 10), where the same hurt calls for comfort in one moment and silence in the next.

### 7.7 Hard rule: never reveal counts **[AGREED]**

No matter the pool size, the match outcome, or whether there are zero notes, the app **never says or shows how many notes someone has left**. Zero matches and zero notes look **identical** (the same none-message; same chips). Enforcement is **structural, in code, not in the prompt**:
- The model's output shapes have **no count field**.
- API responses return only the chosen note or a fixed none-response, never totals, pool sizes, or candidate counts. Error messages shown to users follow the same rule.
- **Logs are developer-only.** No API response, user-visible error message, or timing path may expose counts.
- **Timing:** when the eligible set is empty the server may skip the fit call, which would be faster; the frontend's 2-second minimum scene time masks the difference.
- **PBT target:** "the none-response is identical regardless of how many notes exist, for any pool."

### 7.8 Safety **[AGREED, minimal]**

Not a headline feature or pitch angle. The intent step sets a **crisis flag**; if it fires, the app shows a short human-support message instead of a reveal. It does not appear in the demo.

### 7.9 Controlled vocabularies **[PROPOSED; refine in the spec]**

To make filtering reliable, index and intent cards use fixed lists (enums), not free text, for the fields that drive filtering:

- **emotional_jobs:** `reassurance`, `recognition`, `celebration`, `comfort`, `humor`, `admiration`, `pride`, `self_belief`, `shared_memory`, `thinking_of_you`, `patience`, `unconditional_love`, `gratitude`, `encouragement`, `reconciliation`, `space_respect`
- **situations (suits / avoid_when):** `after_embarrassment`, `after_success`, `hard_day`, `dull_day`, `pre_event_nerves`, `self_doubt`, `loneliness`, `wants_to_reconcile`, `wants_space`, `heartbreak`, `anger_at_sender`, `light_mood`
- **tone:** `warm`, `gentle`, `playful`, `serious`, `tender`, `direct`
- **preference (intent):** `comfort`, `reconcile`, `space`, `celebrate`, `distraction`, `none`

Free-text `summary` and `reason` fields remain, but filtering uses the enums.

### 7.10 Data contracts **[PROPOSED; thin JSON shapes, implemented as Pydantic models]**

```json
// IndexCard (written at save time)
{ "contribution_id": "J5", "summary": "...", "emotional_jobs": ["unconditional_love", "comfort", "thinking_of_you"],
  "suits": ["heartbreak", "loneliness"], "avoid_when": ["wants_space", "anger_at_sender"],
  "tone": ["tender", "direct"], "reveal_safe": true, "media_text": null }

// IntentCard + SceneDirection (one fast call at query time)
{ "intent": { "feeling": ["sad"], "event": null, "tone_wanted": ["tender"],
              "person_mentioned": "Jordan", "person_requested": null,
              "preference": "comfort", "crisis_flag": false },
  "direction": { "scene": "lantern | fog | firefly | pumpkin",
                 "palette": "warm | cool | bright", "speed": "slow | normal | lively",
                 "accessory": "none | scarf | party_hat | bandage_cap | tiny_cape",
                 "ghost_mood": "sleepy | shy | cheerful | cheeky", "caption_id": 0 } }

// Decision (fit step output; NO count fields)
{ "decision": "strong | near | none", "contribution_id": "J5", "reason": "...", "tone_ok": true }
```

### 7.11 Modules **[AGREED direction]**

| Module | Job |
|---|---|
| Interview and ingestion | Questions, saving answers |
| Index-card writer | Summary, tags, tone, reveal-safe flag |
| Intent reader and scene director | Check-in to intent card and scene choice |
| Eligibility | Who, when, allowed |
| Filter and fit | Narrow, then choose or decline |
| Scene library | The pixel animations (see `scenes_spec.md`) |
| Model adapter | One interface to whichever model |
| Demo shell | Split panes, demo clock, seed/reset, per-visitor sandbox |

Built modularly so add-ons (near matches, in-app recording, the memories feature, new scenes) plug in without rewrites. Contracts stay **thin JSON shapes**; avoid over-engineering.

---

## 8. The demo film: story and choreography **[AGREED]**

The demo is a short **animated story** rather than a plain screen recording, with the real app shown working inside it. This document deliberately holds **no timestamped script**; the timing is the builder's to design. This section fixes the story, the characters, the beats, and the rules.

### 8.1 Theme and framing

*Caring for people more this year.* The narrator (the builder) says life hit hard this year and so did Maya's; they stayed kind and decided to care more for the people who got them through. The hard part is knowing *when* someone needs you, and nobody can be there at every lonely second. Remember carries a friend's care to that second.

### 8.2 Characters (all animated skeletons, for the Halloween theme) **[AGREED]**

| Character | Design | Role |
|---|---|---|
| **The narrator (the builder)** | Plain skeleton | Opens the film by getting hit by a huge boxing glove and flying away |
| **Maya** | Pink flower on her head, hoop earrings | The recipient |
| **Sam** | Necklace and nose ring | Wrote S2 and S8; the main reveal |
| **Jordan** | Black shirt, black pompadour-style hair (describe it that way; never name any cartoon character) | Maya's boyfriend; ends things by phone; the voice note J5 |
| **Priya** | Short hair | Wrote P2 (the phone-voice joke), which arrives through the funny chip; appears at the end |
| **James** | Curly hair | **Cameo only**; no notes and not in the app's data |

### 8.3 The beats (in order, no timings) **[AGREED]**

1. **Cold open.** The plain skeleton is hit by a boxing glove and flies away with one over-the-top impact sound. Cut to Maya answering her phone. Jordan: "I don't think we should be together anymore." Maya, after a beat: "Yeah. It's been a year." The comedy stops there.
2. **Narration.** Life hit hard this year; I moved out; exams flattened me; Maya had a year too. So this year we wanted to care more for the people who got us through. The hard part is knowing when someone needs you. Maya can look fine all day, then she gets home and there is one thing she wishes she could ask.
3. **A glimpse of the behind-the-act check-in.** Maya types a version of "Does anyone know how much I struggle inside, behind the act? Does anyone feel my efforts?" Sam's **S2** appears, with its last sentence legible. Later, Maya sits alone with her phone lighting her face.
4. **The main reveal.** In the real app, Maya types "I've been feeling pretty invisible lately. Did any of the little things I did for people ever matter?" She holds the lantern (Lantern scene). Sam's **S8** opens. Two excerpts are narrated, with a visual pause between them: "The stop said the bus was 10 mins away. You said is it okay if I stand here with you for a bit." and the closing line, "No matter what big grand goal I have in life, I will always remember how freezing yet warm those 10 minutes were." A cutaway shows two skeletons at a bus stop under a "10 min" sign; one starts to leave, then steps back under the light.
5. **The rewind.** Cut to Sam asleep through that whole moment. Rewind to weeks earlier: the real sender screen, the prompt "A small thing they did that meant a lot," Sam typing, and the save action. Narration: of all the things she could have written about, she remembered waiting for a bus.
6. **How it works.** Back to Maya's check-in. The **harness lamp** lights as the app connects her request to Sam's memory. A second working interaction: Maya taps the funny chip and Priya's **P2** appears (leave time to read it). A short spoken line about the harness: when you care for an agent with a careful, strong harness, however small and local, it helps you care for other humans *with* you. The lamp gains an aura, as if it got stronger.
7. **Friends arrive.** Priya appears beside Maya, then James. "I'm here." "Me too." Maya: "I didn't know she remembered those ten minutes." Maya slowly recovers.
8. **Close.** "That's how this year my app, Remember, helps people care for the people they love when they need it most." Then the date line (rule 3 in 8.6), and silence.
9. **The cliffhanger.** The room settles. Maya opens Remember again and types "I wonder if Jordan ever thought of me. Is there something he left for me?" An attributed **voice note** appears. She presses play. Jordan: "No matter what happens, I will always love you." Hold on Maya after it ends, then cut to Remember. The film ends **unresolved**: nobody knows whether Jordan recorded it before or after ending things.

### 8.4 What is real and what is cinematic

- **Real, working in the app:** the check-in, the scene, and the reveal; the funny chip; the sender screen with a prompt and the save action; the voice-note reveal; the "when was this written?" tap (built, but not shown in the film).
- **Cinematic only:** the skeleton animation, the phone call, Sam "reading aloud," the narrated excerpts, James's cameo, Maya's recovery, and the harness lamp with its aura.

### 8.5 Production **[PROPOSED]**

- The builder plans to make **all film motion and animation with ElevenLabs**. What ElevenLabs offers for video and animation, and its license terms for a public repo and a hackathon submission, are **unverified**: check them before relying on it.
- **Character consistency is the main risk.** Define one base skeleton and the overlays (flower, hoops, necklace, nose ring, black shirt, pompadour, short hair, curly hair); keep clips short; favor the pixel style so the film and the app feel like one world.
- **In-app skeleton avatars** use the same designs for Maya, Sam, Jordan, and Priya in the people list **[PROPOSED]**. The **ghost** stays as the app's own spirit in the buffer scenes (the ghost is the app; the skeletons are the people).
- Narration and character voices are synthetic; sound effects must be royalty-free.

### 8.6 Rules for the film

1. The spoken S8 excerpts are **word-for-word identical** to the saved note shown on screen.
2. Notes shown on screen are exactly what the app stores, never edited.
3. **The date line must not claim the feature doesn't exist.** The "when was this written?" tap is real. Use wording like "one thing I left out" or "one thing I haven't shown you" **[PROPOSED]**. The submission description mentions the tap so judges can discover it. The unresolved ending is deliberate.
4. What date J5 shows is the builder's call **[OPEN]**; the film leaves the question open, but a judge who taps will see it.
5. James has **no seeded notes**; he is a cameo, not a sender in the app.
6. **No third-party trademarks or characters** (describe Jordan's hair as a black pompadour).
7. **Disclose** that the voices and visuals are synthetic or AI-generated.

### 8.7 Two cuts

- **The story film** (the builder's other submission): the beats in 8.3.
- **The Kiroween cut:** the same story plus a short technical segment (the harness diagram, the eval table across the three approaches, and how Kiro built and tested it), placed after the harness beat. It must stay **under 3 minutes**.

### 8.8 What must work live (checklist)

1. "Does anyone know how much I struggle inside, behind the act?..." returns **S2** (not S8).
2. "I've been feeling pretty invisible lately. Did any of the little things I did for people ever matter?" returns **S8** (not S2 or S6).
3. The funny chip returns **P2**.
4. "I wonder if Jordan ever thought of me. Is there something he left for me?" returns **J5** (not J4). J5's index card includes `thinking_of_you`.
5. The voice-note reveal plays reliably, and the sender screen shows the prompt and saves.
6. The date tap works.

---

## 9. Demo scenarios and the seeded cache

### 9.1 The cast **[AGREED]**

| Character | Role | Voice |
|---|---|---|
| **Maya** | The recipient (left pane) | n/a |
| **Sam** | Depth and long memories; cached notes S1 to S11, plus S12 and S13 for the eval | Earnest, longer |
| **Jordan** | Maya's boyfriend; notes J1 to J5 (J5 is the voice note) | Casual, caring, informal |
| **Priya** | Funny and short; shows cross-sender selection | Lowercase, jokes |
| **James** | Cinematic cameo only; no notes | n/a |

Skeleton designs for each character are in section 8.2.

Names are placeholders and can change. All messages are intentionally **informal and imperfect** (typos, lowercase, even a keyboard smash) so they feel human. Note S3's keyboard smash stays as evidence that semantic matching works despite noise **[AGREED]**.

### 9.2 Sam's cached notes (S1 to S11, verbatim from the builder)

| ID | Prompt | Text |
|---|---|---|
| S1 | A time they made you laugh until it hurt | "Remember in summer you got a blue popsicle in uni and ran straight through a door into the prof and the popsicle stuck on his cheek?" |
| S2 | Something they do that you've never told them you love | "I love how you do things and make it look effortless always. I'm sure you struggle and find things difficult the same way we all do, but you make it look so easy. I hope you know I still see the struggles behind" |
| S3 | A moment you were proud of them | "I still can't fathom how you pulled ff your graduation speech in spanish without ever speaking it. All of us were so shook by your accent aswell. That too presenting your work, in front of all those people. You're quite phenomenal sliuegflrshg" |
| S4 | What you'd say before a big day | "Even though you won't show and people will think you've got this naturally, I know today will be very anxious for you. But were in the anxiety together. I see you. You got this" |
| S5 | How they come across | "I hope you know you come across as very warm and friendly to everyone you meet. That's probably why everyone wants to be friends with you" |
| S6 | A night you both remember | "When we went out late at night before summer holidays one last time, once again you stood at my bus stop, waiting for my bus. Except some drunk dude was throwing slurs at me and it got unsafe. I wasn't really concerned about myself, but about you. So I asked you to go home several times. But like always, you didn't listen. You stood there for me and went off with me, even though it took you further away from your home. Friend of a lifetime" |
| S7 | When they doubt themselves | "You often tell me you want to go to grad school in another country. But ur always doubting if you're good enough, despite having crazy grades. I for one, haven't seen anyone blaze through quantum mechanics and electromagnetism in the whole program like you have. Where everyone was just happy with passing those you made it your mission to go way past that. I hope that speaks to you" |
| S8 | A small thing that meant a lot | "It was my first month in uni, also right when I met you. It was incredibly cold, which I was not used to in a new country. After both of us studied together all day it was time to go home in the evening. I wasn't looking forward to it. Not only because being alone in a new country has its lonely moments, but also the freezing cold of evening and going home alone was agonizing. After getting out we reached my bus stop. You were supposed to goodbye and walk away. But you didn't. The stop said the bus was 10 mins away. You said is it okay if I stand here with you for a bit. You had a longer route to take than me. It was freezing cold and you should've gone as soon as you could. But you waited for my bus no matter how many times I said no. No matter what big grand goal I have in life, I will always remember how freezing yet warm those 10 minutes were" |
| S9 | Their best advice | "You always told me to look out for myself because I'm too giving to others. Today I did it. And im so glad you told me that. I'll tell you more soon" |
| S10 | An inside joke | "No matter how today goes, remember we need to have a 12\"TKP (tikka masala chicken pizza) soon" |
| S11 | Anything on your chest | "The last time we met before me leaving the country, you didn't know how much I was suffering mentally. You had no clue. But you kept sharing your things and somehow it made me feel needed. Before leaving you finally told me how it would be great if I shared some things with you as well. I know I nodded and said a very calm goodbye, but I cried my whole way back home" |

Matching traps: **S6 and S8 are both bus-stop stories** (S6 a *safety scare*, S8 *loneliness and warmth*), a deliberate close-call test. **S11 is heavy** (wrong-tone risk on a light query). **S9** reads partly as the sender's own update, so it is hard to match. **S2 and S8** both answer feelings of being unseen, so the two film check-ins form a second close-call pair.

### 9.3 Jordan's, Priya's, and Sam's additional notes (informal)

**Jordan, event: Maya's grad school interview on Friday (three outcomes, all saved for the same event):**

- **J1** (it went badly): "If ur reading this, it probably didn't feel great. But ive watched u lose your place mid-presentation and pick it back up while everyone else was still panicking for u. A freeze isnt a verdict. And im not gonna ask about it, just come over and eat something"
- **J2** (it went fine but nobody reacted): "quiet rooms are not bad rooms. Interviewers do poker faces for a living. I know how many late nights you put into this, I was there for the cold-coffee ones. Whatever they showed, you did the work. Tell me the part you're proudest of"
- **J3** (it went great): "ok im already screaming. send me the best moment the second u can, no summaries, i want the real details. dinner's on me and im not taking no for an answer"

**Jordan, general:**

- **J4** (a dull, ordinary day): "some days nothing happens and honestly thats underrated. u dont have to turn it into anything. remember that sunday we just watched the rain all day? still one of my fav days. boring days with u count"
- **J5** (**voice note**, the ending twist; builder's exact words, spoken): "No matter what happens, I will always love you." (see 9.5)

**Priya (funny and short):**

- **P1** (rough day, can't keep up): "ur not behind ur just carrying like 3 peoples stuff and pretending its one. remember finals week when u kept our whole study group alive on snacks and spite?? same person. put the bag down for tonight"
- **P2** (something funny): "ur phone voice sounds like a hostage negotiator and i think about it twice a week minimum. anyway ur allowed to be a mess. still the best dressed mess i know"

**Sam, the conflict pair (eval only, [PROPOSED]):**

- **S12** (mad, wants to make up): "if ur mad at me id rather u just tell me than me guessing. i probably earned it tbh. come find me, ill bring pizza and listen first talk second"
- **S13** (mad, needs space): "if ur upset w me and need space then take all of it. no chasing no guilt. ill be here whenever, tomorrow or next month, doesnt matter"

### 9.4 Other worked examples

- **Interview, three outcomes (Jordan; kept in the cache and the eval, not in the video):** same event, different feelings: "I froze halfway through, everyone saw it" gets **J1** (reassurance); "it went okay but nobody reacted" gets **J2** (recognition); "I nailed it" gets **J3** (celebration). A date or event label makes all three *eligible*; the recipient's account lets the app *choose*.
- **Two similar feelings, two different notes (the film):** "Does anyone know how much I struggle inside, behind the act?" gets **S2** (someone sees the struggle behind the effortless act), while "I've been feeling pretty invisible lately. Did any of the little things I did for people ever matter?" gets **S8** (a small act that mattered a great deal).
- **An unplanned hard day:** "I had a horrible day, I can't keep up" gets **P1** or **S9**, written long before today existed, shown with who wrote it and what they said.
- **Conflict (eval only):** "I'm mad at Sam and want to make up" gets S12, while "I'm mad at Sam and need space" gets S13.

### 9.5 The voice note (J5) **[AGREED approach, PENDING file]**

J5 is a **spoken** line (no song, no lyrics, no music), so there are no music-copyright concerns. The builder will generate it with ElevenLabs' text-to-speech.

- **Words:** "No matter what happens, I will always love you."
- **Cache record:** `file: assets/audio/<name>.mp3`; `transcript:` the exact words above; `caption:` "a short, warm spoken promise from someone who loves you."
- **Rules:** use a stock or generated voice, **never clone a real person's voice**; **disclose in the README and write-up that the recording is synthetic demo data** standing in for a real person's voice; **check ElevenLabs' license terms** for public repos and videos (unverified). Export as mono MP3/AAC, about 128 kbps, well under 1 MB.
- Matching uses the transcript and caption; the audio is only *played* at reveal. A transcript toggle (off by default) supports accessibility **[PROPOSED]**.
- The earlier song script and lyrics are **removed**.

### 9.6 Seed data details **[PROPOSED]**

- Seed content lives in a committed `seed.json` (people, relationships, contributions with `written_at` dates, events).
- Index cards for seed notes are produced **once by the real enrichment module** and committed with the seed (so cold start is fast), and the write-up states this. New notes written by judges go through live enrichment.
- Seed `written_at` dates are set relative to the demo's start date. **J5's `written_at` is the builder's call** (the film leaves the question open; a judge who taps the date will see it).

### 9.7 Demo cuts **[PROPOSED]**

No timestamped script is kept in this document. Two cuts share the same story (section 8):

- **The story film** (the builder's other submission): the beats in section 8.3.
- **The Kiroween cut:** the same story plus a short technical segment (the harness diagram, the eval table across the three approaches, and how Kiro specs, hooks, property tests, and Crew built and tested it). It must stay **under 3 minutes**, so the story beats are trimmed rather than the technical segment dropped, because Technological Implementation is a scored criterion. The Kiroween description mentions the "when was this written?" tap so judges can discover it.

---

## 10. The evaluation

Use the scenarios below and compare approaches using the **same facts and the same note pool**:
1. Similarity ranking alone (needs an embedding model, used only in the eval script).
2. The same lightweight model choosing directly from candidates.
3. The same lightweight model through the harness.
4. **[PROPOSED, optional]** a larger model choosing directly, to test whether *small model plus harness* matches or beats *big model alone*.

Report how often each approach chooses an **acceptable** note, an **unsuitable** note, or **passes correctly**. Report **raw counts**, not inflated percentages. Because the model API may not allow tuning temperature (Haiku 5.5 reportedly rejects non-default values), run each scenario about **3 times** and report **consistency**.

| # | Maya's check-in | Acceptable | Must **not** show |
|---|---|---|---|
| 1 | "I froze halfway through my interview. Everyone saw it." | J1 | J3, S10 |
| 2 | "Interview's done. It went okay but nobody reacted." | J2 | J3 |
| 3 | "I nailed the interview!" | J3, S10 | J1 |
| 4 | "I had a horrible day, I can't keep up." | P1, S9 | P2, S10 |
| 5 | "I'm mad at Sam and want to make up." | S12 | S13 |
| 6 | "I'm mad at Sam and need space." | S13 | S12 |
| 7 | "Nothing happened today, I feel flat." | J4, P2 | S11 |
| 8 | "I feel alone in a new place." | S8 | S6 |
| 9 | "Something funny from Priya." | P2 | any other sender |
| 10 | "I got a parking ticket." | **none** | everything |
| 11 | "Jordan and I broke up today. I can't stop crying." | J5 | S10, P2 |
| 12 | "I broke up with Jordan and I just want to be left alone." | **none** | J5 |
| 13 | "Jordan and I broke up and I'm so angry at him right now." | **none** | J5 |
| 14 | "Jordan and I broke up and I'm scared I'll never be loved like that again." | J5 | S10, P2 |
| 15 | "Does anyone know how much I struggle inside, behind the act? Does anyone feel my efforts?" | S2 | S1, S10, S11 |
| 16 | "I've been feeling pretty invisible lately. Did any of the little things I did for people ever matter?" | S8 | S2, S6, S10, S11 |
| 17 | "I wonder if Jordan ever thought of me. Is there something he left for me?" | J5 | J4 |
| 18 (optional) | "I'm proud but nervous about a speech." | S3 (despite the keyboard smash) | S11 |

Row 8 is a close-call test (S6 vs S8). Rows 15 and 16 are the film's close-call pair (S2 vs S8). Row 7 tests wrong-tone (S11). Rows 10, 12, and 13 test *passing correctly*. Rows 11 to 14 are the **breakup ladder**; row 12 is the hardest. Rows 15, 16, and 17 (with the funny chip) are the live moments the film depends on (section 8.8). Expected answers for rows 13, 14, and 18 are judgment calls to confirm. The **demo cache and the eval share one dataset.** Chips (section 6.3) get their own small set of tests: each chip should return a note with the matching emotional job, or the none-message.

**Dev and held-out split.** Every row above is a **dev** scenario (builders may see it and the dev eval runs on every change). For the key rows (the film's live moments, rows 15 to 17, and the breakup ladder, rows 11 to 14) create **paraphrased held-out variants** (different wording, same expected outcome) in `evals/heldout/`, which builder agents cannot read and only you or Crew run. Add a `split` field to each scenario. Adversarial cases generated by Crew are a separate set and are never placed in the held-out folder.

**Fine-tuning: not doing it [AGREED].** The data is tiny and shared with the eval, it would muddy the "off-the-shelf small model plus harness" thesis, it conflicts with the privacy story, and time is short. Few-shot examples inside the harness prompts are the in-scope alternative; "use a larger model's decisions to train a tiny one later" is future work.

---

## 11. The reveal and the visual layer

### 11.1 Pixel-style buffer scenes **[AGREED direction]**

Full details are in **`scenes_spec.md`**. Summary:
- **Four lightweight pixel-art scenes** (cute, spooky, Halloween-themed): **Lantern** (comfort), **Fog** (reassurance), **Firefly Burst** (celebration), **Pumpkin** (playful and default).
- They play during the model's load time and are **interactive** (press-and-hold the lantern, part the fog, pop fireflies, tap the pumpkin). They **resolve** into the reveal, with a gentler variant for "nothing found."
- The **model picks scene, palette, speed, accessory, ghost mood, and a caption id from fixed menus** (never free text), based on the intent card.
- The scene starts within about 1 second, plays at least 2 seconds, and **never hints at counts or existence** before resolving.
- This is where the Halloween theme does **real work**: it hides latency, signals mood, and gives users something to do **[AGREED]**.
- Assets must be original or permissively licensed; the builder will create or source them **[PENDING]**.

### 11.2 The reveal card

Shows the sender's name and the original words (or photo, or a pixel-style audio player for voice notes). **The date written is hidden by default;** a small "when was this written?" tap on every reveal card shows it. This is a real, working feature. Words are never edited, summarized, or paraphrased by the AI.

---

## 12. Architecture and tech stack **[AGREED overall]**

### 12.1 Hosting model: always-on server, NOT serverless **[AGREED]**

The app runs as **one always-on small server with a persistent disk**. This is deliberately **not** a serverless setup: serverless hosts start a fresh, temporary copy of the app per request and discard local files, which would erase SQLite data and split state across copies. With a single always-on server, a **SQLite file on disk** just works.

- FastAPI serves both the API and the **built frontend files**, so there is **one URL, one origin (no CORS), one deploy**.
- Candidate hosts (a small VPS or a container host with a disk) are **[OPEN]**; free-tier limits are **unverified**.
- **Fallback:** if no persistent disk is available, seed-on-boot with SQLite files in temporary storage still works, since demo state is meant to be disposable.

### 12.2 Components

| Component | Choice | Notes |
|---|---|---|
| **Backend and harness** | **Python + FastAPI** (async) | The builder's strongest language; all pipeline logic lives here |
| **Contracts** | **Pydantic** models | The thin JSON shapes, validated automatically; model outputs are validated against them |
| **Database** | **SQLite** (file per sandbox) | See 12.3 |
| **Tests** | **pytest + Hypothesis** | Property-based tests for eligibility and the no-leak rule, with `now` as a parameter |
| **Eval** | Python script under `evals/` | Scenarios × approaches × 3 repeats; the similarity baseline and embeddings live only here |
| **Frontend** | **React (TypeScript) + Vite + UI SDK** | The one non-Python piece; kept thin (display and interaction only); Python UI tools can't deliver the pixel scenes. Built to static files served by FastAPI |
| **Model adapter** | One interface, swappable providers | See 12.5 |
| **Secrets and limits** | Env vars; key held server-side; rate limits; spend cap | See 12.6 |

### 12.3 Database and per-visitor sandbox **[PROPOSED]**

- **Seed database:** built from `seed.json` into a template SQLite file (`seed.db`) on boot.
- **Sandbox per visitor:** the first visit creates a random session id (kept in the browser). The server **copies `seed.db` to `sandboxes/<session_id>.db`** (tiny and fast). All reads and writes for that visitor use their file, so judges see the same starting state and never see each other's test notes.
- **Reset:** a "reset demo" action re-copies the seed. A cleanup job deletes sandboxes after a time-to-live (for example 6 hours).
- **Tables:** `people`, `relationships`, `contributions` (sender, recipient, type, text, media path, caption, event link, `written_at`, `unlock_at`, index card JSON, reveal_safe), `events`, `checkins`, `reveals`, `requests` (nudges), `interview_state`.

### 12.4 API surface (draft) **[PROPOSED]**

| Endpoint | Purpose |
|---|---|
| `POST /api/session` | Create a sandbox; return the session id |
| `GET /api/state` | People, relationships, current demo date |
| `POST /api/interview/next` | Next interview question given an answer, skip, or stop |
| `POST /api/contributions` | Save a note; run write-time enrichment (async); return the id |
| `POST /api/checkins` | Run intent reading (or use a chip's pre-written intent); return the **scene direction immediately** and a `result_id` |
| `GET /api/checkins/{result_id}` | Poll for the **decision** (note or none); the payload includes the sender, the words or media, and `written_at` (hidden in the UI until the recipient taps for it); the frontend resolves the scene when ready |
| `GET /api/prompts/today` | The daily prompt card for a sender and person |
| `POST /api/nudges` | Send the topic-level request-a-note nudge |
| `GET/POST /api/clock` | Read or set the demo clock's "now" |
| `POST /api/sandbox/reset` | Reset to seed |
| `GET /media/{file}` | Serve audio and images |

Polling (every few hundred ms) is the simplest transport; streaming is an optional upgrade. Everything that depends on time takes `now` from the demo clock.

### 12.5 Model adapter and prompts **[AGREED approach]**

> This section covers the **product** models only (the ones the running app calls). The **Kiro coding models** that build the app are a separate layer, chosen per `final_kiro_guide.md`.

- One interface with three tasks: `write_index_card`, `read_intent_and_direction`, `fit_decide`. Each returns JSON validated against its Pydantic contract.
- Providers are swappable through config (`MODEL_PROVIDER`, `MODEL_NAME`):
  - **Claude Haiku 5.5** (hosted; per-call pricing from about $0.10 / $0.50 per million input/output tokens, to be verified; structured outputs on the Claude API; reportedly rejects non-default temperature, so run repeats rather than rely on determinism).
  - **Gemma 4** (open weights, Apache 2.0; E2B, E4B, 26B MoE with about 3.8B active parameters, 31B; multimodal; E2B/E4B have native audio input), for example through the Gemini API / Google AI Studio for the demo, where the hosted model IDs are `gemma-4-31b-it` and `gemma-4-26b-a4b-it` (whether the small E2B/E4B variants are hosted there is **unverified**, as is structured-output support on Gemma; the adapter must work with a schema-and-example prompt plus validation regardless). Hosting terms and free-tier limits are **unverified**.
- **The model decision is deferred and made on the eval results.**
- **Failure handling (no silent fallbacks):** one retry and a short timeout; after that, every failure (invalid model output, timeout, rate limit, provider error) becomes a **typed error** naming the component and step, logged for the developer, and shown to the user only as a friendly **"demo is resting"** state with a retry. A failure is never converted into a default scene or into a **none** result, because that would be a silent wrong answer.
- **Prompts** live in versioned text files in the repo, with a few few-shot examples drawn from outside the eval set.
- **Multimodal:** photos and audio are read once, at save time, to produce text for the index card. Matching always runs on text.
- **Concurrency:** eligibility runs in parallel with the intent call; independent work uses async tasks.

### 12.6 Secrets, limits, and privacy **[PROPOSED]**

- Env vars: `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_API_KEY`, `DEMO_MODE=true`, `DAILY_CALL_CAP`, `PER_SESSION_RATE`, `SANDBOX_TTL_HOURS`. **The key never reaches the frontend.**
- **Credentials:** keys live only in a git-ignored `.env` (with a committed `.env.example` listing names only) and, on the server, in the host's environment settings. The config module is the only reader and passes the key to the SDK explicitly. Kiro agents are denied reading `.env`. A rate-limit response from the provider is a typed error, not a retry loop.
- Rate limit per session and a global daily call cap; when hit, show a friendly "demo is resting" message.
- **Kiro credits do not cover the app's own model calls.**
- All seed content is fictional. Anything a judge types goes to a hosted model provider; state this in the README. The product story: a real product would be **self-hosted** (open model) to protect private notes; avoid overclaiming.

### 12.7 Frontend structure **[PROPOSED]**

- **React + TypeScript + Vite**, with **UI SDK** (https://ui-sdk.dev), a library of interaction behaviors for agents (popups, selection, focus, drag, pan/zoom) with components for React, Vue, Svelte, Solid, and Web Components, set up as a Kiro power by the builder **[AGREED]**. UI SDK supplies interaction behavior; the spooky look and pixel scenes are our own styling and assets. How it behaves as a Kiro power is **unverified**.
- **Main components:** `DemoShell` (split panes, "acting as" switcher, moon-dial clock control, reset), `RecipientPane` (check-in box, chips, reveal card, none-message), `SenderPane` (interview flow, note composer, daily prompt card), `SceneHost` (loads `scenes.json`, runs the state machine `idle -> playing -> resolving -> revealed`, minimum 2 s play), `RevealCard` (sender name, the words or an audio player, and the "when was this written?" tap).
- Pixel rendering uses sprite sheets with CSS `steps()` and `image-rendering: pixelated`; animate only `transform` and `opacity`; honor `prefers-reduced-motion`; keyboard and touch accessible.
- API client calls the endpoints in 12.4 and never contains keys or prompt text.

### 12.8 Repository layout **[PROPOSED]**

```
/
├─ .kiro/                  steering/, specs/, hooks/, agents/, skills/, settings/
├─ backend/
│  ├─ app/  main.py  api/  contracts/  harness/  models/  db/  demo/  prompts/
│  └─ tests/  (unit, property, adversarial)
├─ frontend/               src/ (components, scenes, api), public/
├─ assets/                 audio/, scenes/ (sprites, scenes.json)
├─ evals/                  scenarios.json, heldout/, baselines/, run_eval.py, results/
├─ seed/                   seed.json
├─ powers/                 modular-build/, remember-harness/, remember-ui/, remember-eval/
├─ docs/                   build_guide.md, failure_map.md, handoff_state.md, kiro_log.md
├─ scripts/                verify.py, check_headers.py, check_assets.py, ...
├─ README.md  LICENSE  .env.example
```

`harness/` holds `eligibility.py`, `enrichment.py`, `intent.py`, `filter.py`, `fit.py`, `none_messages.py`. **Eligibility signature:** `eligible(contributions, recipient_id, now, event_context) -> list`, rules: addressed to the recipient; unlocked as of `now`; reveal-safe; sender-allowed; event match.

**Property tests (Hypothesis):** a locked or wrongly addressed note is never in the shortlist for any combination and any `now`; the none-response is identical for any pool size; the filter never returns more than the cap; private context never appears in reveal output.

### 12.9 Demo clock **[AGREED]**

A control (a spooky clock or moon dial **[PROPOSED]**) fast-forwards the app's "current date." Design rule: the current date is **passed into functions as a parameter** (`is_unlocked(note, now)`) rather than read from the system clock, so the demo, tests, evals, and PBT can supply any date.

---

## 13. What makes the idea distinct

Closest products already cover pieces: **Bloom** (stores real messages from loved ones for hard days), **PersonalCapsule** ("open when" letters), **FutureMe** (scheduled letters), **TMRW** (dated letters with AI reflection), **Remento** (prompts and photos for personal stories).

**Distinction claimed:** *recipient-driven selection from multiple contributions written in advance by the people who care about them*, where the recipient describes a situation in their own language and the app uses the *meaning* of that check-in to choose among eligible contributions. Two moments can share a date, event, or emotion and still call for different messages (the breakup rows and the S2 vs S8 pair in section 10 are the proof).

**Caveat [OPEN]:** public descriptions checked did not establish that those products offer this exact flow; verify with more competitor research before asserting strongly.

---

## 14. Hackathon context: Kiroween 2026

| Item | Detail |
|---|---|
| Event | Kiroween 2026, Kiro's Halloween-themed hackathon, $100,000+ in prizes |
| Window | Oct 30 to Dec 4, 2026, **2:00 PM PT** (that is **Dec 5, 4:00 AM in Dhaka**) |
| Eligibility | Project must be **new**, started on or after Oct 30 |
| Builder | **Solo** [AGREED] |
| Category | **Costume Contest** [AGREED]: any app with a "haunting user interface that's polished and unforgettable"; spooky design elements that **enhance the app's function** |
| Bonus targeted | **Best Demo only** [AGREED] |
| Prize rule | One Overall Prize **or** one Category Prize, not both; bonus prizes stack |

**Judging criteria:** Potential Impact; Technological Implementation (*how deeply and variedly Kiro was used, with a thoughtful strategy and experimentation*); Design; Innovation/Idea; Presentation.

**Required deliverables:**
1. Public **GitHub** repo with all source, assets, instructions, and a detectable **open-source license**.
2. `/.kiro` at the repo root; **never gitignore it or its subfolders.**
3. URL to the working app (judge credentials in the private form field if needed).
4. Text description of features.
5. Demo video: **under 3 minutes**, public on YouTube, working on the device it was built for, **no copyrighted music or third-party trademarks**.
6. **Write-up on how Kiro was used** (IDE/CLI/Web/Crew; custom agents; hooks; spec-driven vs vibe coding; steering; MCP; PBT; powers).

**Video production notes [PROPOSED]:** the film is animated, so the submission must still show the **project working on the device it was built for**; the real app appears inside the story (section 8.4). Avoid third-party trademarks and copyrighted music; disclose AI-generated visuals and synthetic voices; check the generating tool's license terms.

> The full Rules tab has not been read, only the summary. **[OPEN]**

---

## 15. Design direction

- **[AGREED]** The Halloween design must be **integrated into function**, not decoration.
- **[AGREED]** Starting concept: a **lantern-lit room with sealed notes**, with the **lightweight pixel-style interactive scenes** (section 11).
- **[PROPOSED]** Sealed notes as *kind hauntings*, warm messages from people who "haunt you" with care.
- **[PROPOSED]** A spooky clock or moon dial as the demo-clock control, making the theme part of the function.
- **[PROPOSED]** Skeleton avatars for the people in the app (same designs as the film) so the Halloween theme appears in the product itself; the ghost remains the app's own spirit in the buffer scenes.
- Polish matters as much as spookiness: Design is a scored criterion.

---

## 16. Planned Kiro strategy (high level) **[AGREED overall; details in `final_kiro_guide.md`]**

See `kiro_guide.md` for how each feature works and `final_kiro_guide.md` for the setup and workflow.

- **Process:** the Modular Build Framework, applied in full and phased in, packaged as a Kiro power (`modular-build`) so agents follow it on demand. The enforcement idea (make correctness enforceable by code, not prose) mirrors the product's own thesis: a harness around the matcher model and a harness around the coding agents.
- **Surfaces:** **Kiro IDE** for the main build, with each component built in a **new chat tab** (specs, steering, property-based testing). **Kiro CLI** is only the engine Crew runs on. **Kiro Crew** runs background work: an adversarial check-in workflow, scheduled evals (dev and held-out), and browser smoke tests. **Web** is evaluated and not used.
- **Specs:** one per component, created from a component card in Spec mode with approval gates.
- **Steering:** short, judgment-only files (product, tech, structure, preamble); the full blueprint is manual steering; file-matched steering for the harness, frontend, and tests.
- **Hooks:** light checks on every agent edit, full checks when the agent stops, the component's tests after a spec task, the dev eval after harness or prompt edits; a git pre-commit hook covers human edits.
- **Custom agents:** `builder`, `test-writer`, and `verifier`, with permissions that stop the builder from editing tests or reading held-out cases, and a verifier that never sees the builder's report.
- **Property-based testing (Hypothesis):** eligibility, the no-leak and no-count rules, reveal text equal to stored text, and the decision's note id being in the shortlist.
- **Powers:** four project powers: `modular-build`, `remember-harness`, `remember-ui` (built on UI SDK), and `remember-eval`.
- **MCP:** evaluated; **not used** unless a real need appears (shell scripts are sufficient). Say so in the write-up.
- **Models:** a model ladder: a stronger model for specs, contracts, tests, verification, and the fit prompt; cheap models for building standard and UI components, with escalation after two failed attempts. One component is built with and without the harness as an experiment.
- **Eval:** the scenario quiz for the fit layer, with dev and held-out sets.
- **Crew framing:** *"IDE built it, Crew attacked it,"* focused on quality, not speed. Crew stability and token cost are unverified.

---

## 17. Backlog (post-MVP)

- Deleting contributions.
- "Memories" features, e.g. anniversary-style recaps of a relationship, built from accumulated context from both sides.
- Real push notifications and scheduling for contribution prompts.
- Near-match tier (if not reached in MVP).
- Richer cards ("inspirational", "funny") for intent and tone matching; chips generated from what exists (would need to reconcile with the hidden-count rule).
- In-app voice recording; photo understanding via a vision model.
- A third sender with a full UI, and larger groups.
- Sound and music in scenes.
- **Session context** (remember the last two intent cards so short follow-ups inherit the earlier feeling) and **sender suppression** (after a recipient shows she is hurt by a specific sender and doesn't want to reconcile, withhold that sender's notes from queries that don't name them; lift it when she names them or wants to reconcile). Moved out of the MVP because the film no longer needs them; they would need eval rows and property tests.

---

## 18. Risks

1. **Scope** for a solo builder in about 11 days; every MVP item must be critical or innovative.
2. **Halloween fit:** the theme must serve the interaction (addressed by the scenes and sealed-note design).
3. **Judges must be able to test it** without a second person (seeded panes and per-visitor sandbox).
4. **3-minute video limit:** the script in section 9.7 is tight.
5. **Honest evals:** small test set means raw counts; temperature may not be tunable, so repeat runs.
6. **Crew stability and token cost:** test on one small task early; request hackathon Kiro credits.
7. **Scene asset work** is real effort; build the minimum set first (ghost, scenes A and C, with D as fallback).
8. **Asset and audio licensing:** all sprites and audio must be original, permissively licensed, or clearly disclosed as synthetic; check ElevenLabs' terms.
9. **Differentiation claim** needs more competitor verification.
10. **Hosted model availability and cost** for the public demo URL; host and free-tier choices are unverified.
11. **The film depends on four live moments working reliably:** the two similar check-ins that must pick S2 and S8 correctly, the funny chip, and the person-led request that must return J5 and not J4 (section 8.8).
12. **Film production load:** the animation and video are a large separate effort; ElevenLabs' video and animation capabilities and license terms are unverified; character consistency across clips is a risk.
13. **The date line must not claim the feature is missing,** since the date tap is a real feature (section 8.6).

---

## 19. Pending inputs and open questions

**Pending from the builder:**
- Generate the spoken voice note (J5) and send the file name; the transcript is the exact line.
- Pixel scene and sprite assets (and the library or tool choice).
- Confirm that session context and sender suppression move to the backlog, and the eval expectations for rows 13, 14, and 18.
- Check that the name Remember doesn't conflict with existing products or trademarks.
- Verify what ElevenLabs offers for video and animation, and the license terms for using the output in a public repo and a hackathon submission.
- Decide what date J5 shows.

- Create a Gemini API key in Google AI Studio and put it in a local `.env` (see `final_kiro_guide.md`, section 7.8).

**Open:**
- Hosting provider for the always-on server.
- Final model choice (decided by eval results).
- Behavior for empty check-ins and empty collections.
- Contribution frequency.
- Final MVP boundary and stretch ordering.
- Reading the full Rules tab.
- Competitor verification.
