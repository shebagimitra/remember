import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import scenesManifest from '../../assets/scenes/scenes.json';
import './SceneBFog.css';

const FOG_SPEC = scenesManifest.scenes.find((s) => s.id === 'fog');
const MOON_MODES = ['normal', 'bright', 'sparkle'];
const STARS = [
  { id: 0, x: 10, y: 9, op: 1 },
  { id: 1, x: 18, y: 16, op: 0.7 },
  { id: 2, x: 26, y: 7, op: 0.85 },
  { id: 3, x: 57, y: 10, op: 1 },
  { id: 4, x: 66, y: 18, op: 0.75 },
  { id: 5, x: 71, y: 8, op: 0.9 }
];

/**
 * Validates a RevealDirection object strictly against assets/scenes/scenes.json.
 * Per spec Section 5 & 9: invalid model output is a typed error, never a silent default.
 */
export function validateRevealDirection(direction) {
  if (!direction || typeof direction !== 'object') {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'root',
        message: 'RevealDirection must be an object.'
      }
    };
  }
  if (direction.scene !== 'fog') {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'scene',
        message: `Expected scene "fog", received "${String(direction.scene)}".`
      }
    };
  }
  if (!FOG_SPEC.palettes.includes(direction.palette)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'palette',
        message: `Invalid palette "${String(direction.palette)}".`
      }
    };
  }
  if (!FOG_SPEC.speeds.includes(direction.speed)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'speed',
        message: `Invalid speed "${String(direction.speed)}".`
      }
    };
  }
  if (!FOG_SPEC.accessories.includes(direction.accessory)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'accessory',
        message: `Invalid accessory "${String(direction.accessory)}".`
      }
    };
  }
  if (!FOG_SPEC.ghost_moods.includes(direction.ghost_mood)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'ghost_mood',
        message: `Invalid ghost_mood "${String(direction.ghost_mood)}".`
      }
    };
  }
  const cid = direction.caption_id;
  if (!Number.isInteger(cid) || cid < 0 || cid >= FOG_SPEC.captions.length) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'caption_id',
        message: `Invalid caption_id "${String(cid)}".`
      }
    };
  }
  return { ok: true, value: direction };
}

function prefersReducedMotion() {
  if (typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Scene B: "The Fog" — Buffer Scene Component (C16)
 *
 * Props:
 * - direction: RevealDirection ({ scene: 'fog', palette, speed, accessory, ghost_mood, caption_id })
 * - resolveOutcome: 'pending' | 'found' | 'none'
 * - onResolved: (variant: 'found' | 'none') => void
 * - onTimeout: () => void
 * - onRetry: () => void
 * - onError: (typedError) => void
 * - minPlayMs?: number (default 2000)
 * - patientMs?: number (default 6000)
 * - timeoutMs?: number (default 12000)
 * - className?: string
 */
export function SceneBFog({
  direction,
  resolveOutcome = 'pending',
  onResolved,
  onTimeout,
  onRetry,
  onError,
  minPlayMs = 2000,
  patientMs = 6000,
  timeoutMs = 12000,
  className = ''
}) {
  const validation = useMemo(() => validateRevealDirection(direction), [direction]);

  const [machineState, setMachineState] = useState('playing'); // playing | resolving | revealed | timeout
  const [resolveVariant, setResolveVariant] = useState('');    // '' | 'found' | 'none'
  const [partStep, setPartStep] = useState(0);                 // 0 | 1 | 2 | 3
  const [isPatient, setIsPatient] = useState(false);
  const [moonModeIdx, setMoonModeIdx] = useState(0);           // 0 normal, 1 bright, 2 sparkle
  const [starStates, setStarStates] = useState(() => STARS.map(() => 'idle')); // idle | shooting | gone
  const [graveState, setGraveState] = useState('standing');    // standing | eroding | fallen
  const [accessoryDropped, setAccessoryDropped] = useState(false);

  const startedAtRef = useRef(Date.now());
  const stateRef = useRef(machineState);
  const partRef = useRef(partStep);
  const outcomeRef = useRef(resolveOutcome);
  const dragRef = useRef({ active: false, startX: 0, moved: false });
  const timersRef = useRef({ foundPeak: null, resolve: null, graveFall: null, stars: [] });

  stateRef.current = machineState;
  partRef.current = partStep;
  outcomeRef.current = resolveOutcome;

  const clearAllTimers = useCallback(() => {
    if (timersRef.current.foundPeak) clearTimeout(timersRef.current.foundPeak);
    if (timersRef.current.resolve) clearTimeout(timersRef.current.resolve);
    if (timersRef.current.graveFall) clearTimeout(timersRef.current.graveFall);
    timersRef.current.stars.forEach((id) => clearTimeout(id));
    timersRef.current = { foundPeak: null, resolve: null, graveFall: null, stars: [] };
  }, []);

  useEffect(() => {
    if (!validation.ok && onError) {
      onError(validation.error);
    }
  }, [validation, onError]);

  const executeResolve = useCallback(
    (variant) => {
      if (stateRef.current !== 'playing') return;
      if (timersRef.current.foundPeak) {
        clearTimeout(timersRef.current.foundPeak);
        timersRef.current.foundPeak = null;
      }
      setMachineState('resolving');
      setResolveVariant(variant);
      if (variant === 'found') {
        setPartStep(3);
      }

      const duration = prefersReducedMotion() ? 400 : 720;
      timersRef.current.resolve = setTimeout(() => {
        setMachineState('revealed');
        if (onResolved) onResolved(variant);
      }, duration);
    },
    [onResolved]
  );

  const scheduleFoundIfReady = useCallback(() => {
    if (stateRef.current !== 'playing') return;
    if (outcomeRef.current !== 'found') return;
    if (partRef.current < 3) return;
    if (Date.now() - startedAtRef.current < minPlayMs) return;

    if (!timersRef.current.foundPeak) {
      timersRef.current.foundPeak = setTimeout(() => {
        timersRef.current.foundPeak = null;
        if (stateRef.current === 'playing' && outcomeRef.current === 'found' && partRef.current >= 3) {
          executeResolve('found');
        }
      }, 260);
    }
  }, [executeResolve, minPlayMs]);

  useEffect(() => {
    if (!validation.ok) return undefined;

    const intervalId = setInterval(() => {
      if (stateRef.current !== 'playing') return;
      const elapsed = Date.now() - startedAtRef.current;

      if (elapsed >= patientMs) {
        setIsPatient(true);
      }

      if (outcomeRef.current === 'found' && elapsed >= minPlayMs) {
        scheduleFoundIfReady();
      }

      if (outcomeRef.current === 'none' && elapsed >= minPlayMs) {
        executeResolve('none');
      }

      if (elapsed >= timeoutMs) {
        clearAllTimers();
        setMachineState('timeout');
        if (onTimeout) onTimeout();
      }
    }, 100);

    return () => {
      clearInterval(intervalId);
      clearAllTimers();
    };
  }, [
    validation.ok,
    minPlayMs,
    patientMs,
    timeoutMs,
    scheduleFoundIfReady,
    executeResolve,
    clearAllTimers,
    onTimeout
  ]);

  const advanceFogPart = useCallback(() => {
    if (stateRef.current !== 'playing') return;

    if (prefersReducedMotion()) {
      if (outcomeRef.current === 'found' && Date.now() - startedAtRef.current >= minPlayMs) {
        setPartStep(3);
        executeResolve('found');
        return;
      }
      setPartStep((p) => (p < 3 ? 3 : 0));
      return;
    }

    setPartStep((prev) => {
      const next = prev < 3 ? prev + 1 : outcomeRef.current === 'found' ? 3 : 0;
      partRef.current = next;
      return next;
    });
    setTimeout(scheduleFoundIfReady, 0);
  }, [executeResolve, minPlayMs, scheduleFoundIfReady]);

  const handleStarClick = (idx) => {
    if (machineState !== 'playing' || starStates[idx] !== 'idle') return;
    if (prefersReducedMotion()) {
      setStarStates((prev) => prev.map((s, i) => (i === idx ? 'gone' : s)));
      return;
    }
    setStarStates((prev) => prev.map((s, i) => (i === idx ? 'shooting' : s)));
    const tid = setTimeout(() => {
      setStarStates((prev) => prev.map((s, i) => (i === idx ? 'gone' : s)));
    }, 500);
    timersRef.current.stars.push(tid);
  };

  const handleGraveClick = () => {
    if (machineState !== 'playing' || graveState !== 'standing') return;
    if (prefersReducedMotion()) {
      setGraveState('fallen');
      return;
    }
    setGraveState('eroding');
    timersRef.current.graveFall = setTimeout(() => {
      timersRef.current.graveFall = null;
      setGraveState('fallen');
    }, 230);
  };

  if (!validation.ok) {
    return (
      <div className={`sf-root ${className}`.trim()} role="region" aria-label="Scene B resting">
        <div className="sf-viewport">
          <div className="sf-resting" aria-live="polite">
            <p className="sf-resting-title">The demo is resting</p>
            <p className="sf-resting-copy">
              Something didn't line up cleanly. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sf-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const { palette, speed, accessory, ghost_mood: mood, caption_id: captionId } = validation.value;
  const caption = FOG_SPEC.captions[captionId];
  const controlsDisabled = machineState !== 'playing';
  const ghostOut = partStep >= 2 || resolveVariant === 'found';

  return (
    <div
      className={`sf-root ${className}`.trim()}
      data-palette={palette}
      data-speed={speed}
      data-mood={mood}
      data-part={String(partStep)}
      data-patient={String(isPatient)}
      data-resolve={resolveVariant}
      data-moon-mode={MOON_MODES[moonModeIdx]}
      data-grave={graveState}
    >
      <div className="sf-viewport">
        <div className="sf-pips" aria-hidden="true">
          <span className="sf-pip" />
          <span className="sf-pip" />
          <span className="sf-pip" />
        </div>

        <button
          type="button"
          className="sf-fog-btn"
          disabled={controlsDisabled}
          aria-label="Tap or drag across the graveyard path to part the fog"
          onPointerDown={(e) => {
            if (controlsDisabled) return;
            dragRef.current = { active: true, startX: e.clientX, moved: false };
            try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_) {}
          }}
          onPointerMove={(e) => {
            if (!dragRef.current.active || controlsDisabled) return;
            if (Math.abs(e.clientX - dragRef.current.startX) >= 34) {
              dragRef.current.moved = true;
              dragRef.current.startX = e.clientX;
              advanceFogPart();
            }
          }}
          onPointerUp={() => {
            if (!dragRef.current.active) return;
            dragRef.current.active = false;
            if (!dragRef.current.moved) advanceFogPart();
          }}
          onPointerCancel={() => { dragRef.current.active = false; }}
          onKeyDown={(e) => {
            if (e.key === ' ' || e.key === 'Enter') {
              e.preventDefault();
              advanceFogPart();
            }
          }}
        />

        <button
          type="button"
          className="sf-hitbox sf-hb-moon"
          disabled={controlsDisabled}
          aria-label="Cycle moon glow: normal, bright, or sparkling"
          onClick={() => setMoonModeIdx((idx) => (idx + 1) % MOON_MODES.length)}
        />

        {STARS.map((st, idx) => (
          <button
            key={st.id}
            type="button"
            className={`sf-hitbox sf-hb-star sf-hb-star-${idx}`}
            disabled={controlsDisabled || starStates[idx] !== 'idle'}
            aria-label={`Tap star ${idx + 1} to send a shooting star`}
            onClick={() => handleStarClick(idx)}
          />
        ))}

        <button
          type="button"
          className="sf-hitbox sf-hb-grave"
          disabled={controlsDisabled || graveState !== 'standing'}
          aria-label="Tap the left tombstone to make it erode and fall"
          onClick={handleGraveClick}
        />

        <button
          type="button"
          className="sf-hitbox sf-hb-accessory"
          disabled={controlsDisabled || accessory === 'none' || accessoryDropped}
          aria-label="Tap the ghost's accessory to knock it off for this replay"
          onClick={() => setAccessoryDropped(true)}
        />

        <svg
          className="sf-svg"
          viewBox="0 0 80 80"
          xmlns="http://www.w3.org/2000/svg"
          role="img"
          aria-label="A moonlit pixel graveyard path with drifting fog, tiny tombstones, and a shy ghost peeking from behind one"
        >
          {/* 1. Sky, Stars & 3-State Moon */}
          <g>
            <rect x="0" y="0" width="80" height="44" fill="var(--c-sky)" />
            {STARS.map((st, idx) => (
              <g
                key={st.id}
                className={`sf-star ${
                  starStates[idx] === 'shooting'
                    ? 'sf-shooting'
                    : starStates[idx] === 'gone'
                      ? 'sf-gone'
                      : ''
                }`}
              >
                <rect className="sf-star-trail" x={st.x - 3} y={st.y - 2} width="1" height="1" fill="var(--c-glow)" opacity="0.5" />
                <rect className="sf-star-trail" x={st.x - 2} y={st.y - 1} width="2" height="1" fill="var(--c-moon)" opacity="0.8" />
                <rect x={st.x} y={st.y} width="1" height="1" fill="var(--c-moon)" opacity={st.op} />
              </g>
            ))}

            <g className="sf-moon-halo">
              <rect x="26" y="1" width="28" height="24" fill="var(--c-glow)" opacity="0.22" />
              <rect x="30" y="4" width="20" height="18" fill="var(--c-glow)" opacity="0.32" />
              <rect x="33" y="6" width="14" height="14" fill="var(--c-moon)" opacity="0.26" />
            </g>

            <rect x="37" y="8" width="6" height="1" fill="var(--c-moon)" />
            <rect x="36" y="9" width="8" height="6" fill="var(--c-moon)" />
            <rect x="37" y="15" width="6" height="1" fill="var(--c-moon)" />
            <rect x="38" y="10" width="2" height="1" fill="var(--c-glow)" opacity="0.35" />
            <rect x="41" y="13" width="2" height="1" fill="var(--c-glow)" opacity="0.35" />

            <g className="sf-moon-sparkles">
              <g className="sf-sparkle-a">
                <rect x="32" y="6" width="1" height="3" fill="var(--c-moon)" />
                <rect x="31" y="7" width="3" height="1" fill="var(--c-moon)" />
                <rect x="47" y="15" width="1" height="3" fill="var(--c-moon)" />
                <rect x="46" y="16" width="3" height="1" fill="var(--c-moon)" />
              </g>
              <g className="sf-sparkle-b">
                <rect x="47" y="6" width="1" height="3" fill="var(--c-glow)" />
                <rect x="46" y="7" width="3" height="1" fill="var(--c-moon)" />
                <rect x="33" y="17" width="2" height="1" fill="var(--c-moon)" />
                <rect x="34" y="16" width="1" height="2" fill="var(--c-glow)" />
              </g>
            </g>

            <rect x="0" y="34" width="28" height="10" fill="var(--c-hill)" />
            <rect x="4" y="32" width="16" height="2" fill="var(--c-hill)" />
            <rect x="50" y="35" width="30" height="9" fill="var(--c-hill)" />
            <rect x="58" y="33" width="18" height="2" fill="var(--c-hill)" />
            <rect x="6" y="22" width="2" height="14" fill="var(--c-bg)" opacity="0.75" />
            <rect x="3" y="24" width="3" height="1" fill="var(--c-bg)" opacity="0.75" />
            <rect x="8" y="26" width="4" height="1" fill="var(--c-bg)" opacity="0.75" />
            <rect x="11" y="24" width="1" height="2" fill="var(--c-bg)" opacity="0.75" />
            <rect x="0" y="40" width="80" height="1" fill="var(--c-bg)" opacity="0.7" />
            {[5, 11, 17, 23, 56, 62, 68, 74].map((x) => (
              <rect key={x} x={x} y="37" width="1" height="6" fill="var(--c-bg)" opacity="0.7" />
            ))}
          </g>

          {/* 2. Ground & Winding Path */}
          <g>
            <rect x="0" y="43" width="80" height="37" fill="var(--c-ground)" />
            <rect x="35" y="43" width="10" height="5" fill="var(--c-path)" />
            <rect x="33" y="48" width="13" height="6" fill="var(--c-path)" />
            <rect x="30" y="54" width="17" height="7" fill="var(--c-path)" />
            <rect x="27" y="61" width="22" height="9" fill="var(--c-path)" />
            <rect x="23" y="70" width="29" height="10" fill="var(--c-path)" />
            <rect x="37" y="45" width="5" height="2" fill="var(--c-stone)" opacity="0.45" />
            <rect x="35" y="51" width="7" height="2" fill="var(--c-stone)" opacity="0.4" />
            <rect x="33" y="58" width="9" height="3" fill="var(--c-stone)" opacity="0.4" />
            <rect x="30" y="66" width="12" height="3" fill="var(--c-stone)" opacity="0.38" />
            <rect x="28" y="73" width="14" height="3" fill="var(--c-stone)" opacity="0.35" />
          </g>

          {/* 3. Back Fog Layer */}
          <g className="sf-fog-left">
            <g className="sf-fog-back" opacity="0.34">
              <rect x="0" y="38" width="26" height="5" fill="var(--c-fog-back)" />
              <rect x="6" y="36" width="14" height="2" fill="var(--c-fog-back)" />
              <rect x="40" y="41" width="30" height="6" fill="var(--c-fog-back)" />
              <rect x="48" y="39" width="16" height="2" fill="var(--c-fog-back)" />
              <rect x="80" y="38" width="26" height="5" fill="var(--c-fog-back)" />
              <rect x="86" y="36" width="14" height="2" fill="var(--c-fog-back)" />
              <rect x="120" y="41" width="30" height="6" fill="var(--c-fog-back)" />
              <rect x="128" y="39" width="16" height="2" fill="var(--c-fog-back)" />
            </g>
          </g>

          {/* 4. Hidden Bat */}
          <g className="sf-bat">
            <g className="sf-bat-bob">
              <g className="sf-bat-0">
                <rect x="24" y="25" width="3" height="2" fill="var(--c-bg)" />
                <rect x="27" y="26" width="4" height="3" fill="var(--c-bg)" />
                <rect x="31" y="25" width="3" height="2" fill="var(--c-bg)" />
                <rect x="28" y="27" width="1" height="1" fill="var(--c-moon)" />
                <rect x="30" y="27" width="1" height="1" fill="var(--c-moon)" />
              </g>
              <g className="sf-bat-1">
                <rect x="24" y="28" width="3" height="2" fill="var(--c-bg)" />
                <rect x="27" y="26" width="4" height="3" fill="var(--c-bg)" />
                <rect x="31" y="28" width="3" height="2" fill="var(--c-bg)" />
                <rect x="28" y="27" width="1" height="1" fill="var(--c-moon)" />
                <rect x="30" y="27" width="1" height="1" fill="var(--c-moon)" />
              </g>
            </g>
          </g>

          {/* 5. Left Tombstone (erodes & falls) + Tiny Flower */}
          <g>
            <rect x="11" y="56" width="12" height="2" fill="var(--c-stone-dark)" />
            <g className="sf-grave-body">
              <rect x="13" y="44" width="8" height="1" fill="var(--c-stone)" />
              <rect x="12" y="45" width="10" height="11" fill="var(--c-stone)" />
              <rect x="20" y="45" width="2" height="11" fill="var(--c-stone-dark)" />
              <rect x="14" y="48" width="4" height="1" fill="var(--c-stone-dark)" />
              <rect x="15" y="50" width="3" height="1" fill="var(--c-stone-dark)" />
              <g className="sf-grave-cracks">
                <rect x="13" y="46" width="1" height="2" fill="var(--c-bg)" />
                <rect x="14" y="47" width="2" height="1" fill="var(--c-bg)" />
                <rect x="16" y="48" width="1" height="2" fill="var(--c-bg)" />
                <rect x="18" y="52" width="2" height="1" fill="var(--c-bg)" />
                <rect x="17" y="53" width="1" height="3" fill="var(--c-bg)" />
                <rect x="12" y="54" width="2" height="2" fill="var(--c-ground)" />
              </g>
            </g>
            <g className="sf-grave-dust">
              <rect x="10" y="53" width="2" height="1" fill="var(--c-fog-front)" />
              <rect x="15" y="43" width="1" height="1" fill="var(--c-fog-front)" />
              <rect x="21" y="51" width="2" height="1" fill="var(--c-fog-back)" />
            </g>
            <g className="sf-grave-rubble">
              <rect x="15" y="55" width="2" height="2" fill="var(--c-stone)" />
              <rect x="19" y="56" width="2" height="1" fill="var(--c-stone)" />
              <rect x="8" y="57" width="2" height="1" fill="var(--c-stone-dark)" />
            </g>
            <g className="sf-flower">
              <rect x="22" y="53" width="1" height="4" fill="#6ab586" />
              <rect x="23" y="55" width="1" height="1" fill="#6ab586" />
              <rect x="21" y="52" width="3" height="1" fill="var(--c-flower)" />
              <rect x="22" y="51" width="1" height="3" fill="var(--c-flower)" />
              <rect x="22" y="52" width="1" height="1" fill="var(--c-moon)" />
            </g>
          </g>

          {/* 6. Shy Two-Tone Ghost */}
          <g className="sf-ghost-emerge">
            <g className="sf-ghost-rig">
              {accessory === 'tiny_cape' && (
                <g className={`sf-acc ${accessoryDropped ? 'sf-dropped-cape' : ''}`}>
                  <rect x="39" y="52" width="18" height="7" fill="var(--c-acc-1)" />
                  <rect x="38" y="56" width="20" height="3" fill="var(--c-acc-1)" />
                </g>
              )}

              <rect x="45" y="46" width="6" height="1" fill="var(--c-ghost-shade)" />
              <rect x="45" y="47" width="8" height="1" fill="var(--c-ghost-shade)" />
              <rect x="43" y="48" width="10" height="1" fill="var(--c-ghost-shade)" />
              <rect x="43" y="49" width="11" height="1" fill="var(--c-ghost-shade)" />
              <rect x="42" y="50" width="12" height="6" fill="var(--c-ghost-shade)" />
              <rect x="41" y="56" width="14" height="2" fill="var(--c-ghost-shade)" />
              <rect x="41" y="58" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="44" y="58" width="8" height="1" fill="var(--c-ghost-shade)" />
              <rect x="53" y="58" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="45" y="59" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="49" y="59" width="2" height="1" fill="var(--c-ghost-shade)" />

              <rect x="45" y="47" width="5" height="1" fill="var(--c-ghost)" />
              <rect x="45" y="48" width="6" height="1" fill="var(--c-ghost)" />
              <rect x="44" y="49" width="7" height="2" fill="var(--c-ghost)" />
              <rect x="43" y="51" width="8" height="5" fill="var(--c-ghost)" />
              <rect x="43" y="56" width="7" height="1" fill="var(--c-ghost)" />
              <rect x="44" y="57" width="3" height="1" fill="var(--c-ghost)" />
              <rect x="48" y="57" width="2" height="1" fill="var(--c-ghost)" />

              {resolveVariant === 'none' && (
                <g>
                  <rect x="40" y="50" width="2" height="4" fill="var(--c-ghost-shade)" />
                  <rect x="39" y="48" width="2" height="3" fill="var(--c-ghost)" />
                </g>
              )}

              {!ghostOut && mood === 'shy' && (
                <g>
                  <rect x="44" y="51" width="2" height="2" fill="var(--c-eye)" />
                  <rect x="48" y="51" width="2" height="2" fill="var(--c-eye)" />
                  <rect x="43" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="49" y="54" width="2" height="1" fill="var(--c-blush)" />
                </g>
              )}
              {!ghostOut && mood === 'sleepy' && (
                <g>
                  <rect x="44" y="52" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="48" y="52" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="43" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="49" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="46" y="55" width="2" height="1" fill="var(--c-eye)" />
                </g>
              )}
              {!ghostOut && mood === 'cheerful' && (
                <g>
                  <rect x="44" y="51" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="45" y="50" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="48" y="50" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="49" y="51" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="43" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="49" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="46" y="55" width="2" height="1" fill="var(--c-eye)" />
                </g>
              )}
              {!ghostOut && mood === 'cheeky' && (
                <g>
                  <rect x="44" y="50" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="48" y="52" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="43" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="46" y="55" width="3" height="1" fill="var(--c-eye)" />
                </g>
              )}
              {ghostOut && (
                <g>
                  <rect x="44" y="50" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="48" y="50" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="44" y="50" width="1" height="1" fill="var(--c-moon)" opacity="0.7" />
                  <rect x="48" y="50" width="1" height="1" fill="var(--c-moon)" opacity="0.7" />
                  <rect x="43" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="49" y="54" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="46" y="55" width="2" height="1" fill="var(--c-eye)" />
                </g>
              )}

              {accessory === 'bandage_cap' && (
                <g className={`sf-acc ${accessoryDropped ? 'sf-dropped-head' : ''}`}>
                  <rect x="44" y="45" width="8" height="2" fill="var(--c-acc-2)" />
                  <rect x="45" y="44" width="6" height="1" fill="var(--c-acc-2)" />
                  <rect x="46" y="45" width="4" height="1" fill="var(--c-acc-1)" />
                  <rect x="47" y="44" width="2" height="3" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'scarf' && (
                <g className={`sf-acc ${accessoryDropped ? 'sf-dropped-neck' : ''}`}>
                  <rect x="42" y="56" width="12" height="2" fill="var(--c-acc-1)" />
                  <rect x="44" y="56" width="2" height="2" fill="var(--c-acc-2)" />
                  <rect x="49" y="56" width="2" height="2" fill="var(--c-acc-2)" />
                  <rect x="51" y="58" width="2" height="2" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'party_hat' && (
                <g className={`sf-acc ${accessoryDropped ? 'sf-dropped-head' : ''}`}>
                  <rect x="47" y="39" width="2" height="1" fill="var(--c-acc-2)" />
                  <rect x="47" y="40" width="2" height="2" fill="var(--c-acc-1)" />
                  <rect x="46" y="42" width="4" height="2" fill="var(--c-acc-2)" />
                  <rect x="45" y="44" width="6" height="2" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'tiny_cape' && (
                <g className={`sf-acc ${accessoryDropped ? 'sf-dropped-cape' : ''}`}>
                  <rect x="46" y="56" width="4" height="1" fill="var(--c-acc-2)" />
                  <rect x="47" y="57" width="2" height="1" fill="var(--c-acc-2)" />
                </g>
              )}
            </g>
          </g>

          {/* 7. Foreground Right Tombstone + Hidden Pumpkin */}
          <g>
            <rect x="53" y="48" width="9" height="1" fill="var(--c-stone)" />
            <rect x="52" y="49" width="11" height="12" fill="var(--c-stone)" />
            <rect x="61" y="49" width="2" height="12" fill="var(--c-stone-dark)" />
            <rect x="51" y="61" width="13" height="2" fill="var(--c-stone-dark)" />
            <rect x="55" y="52" width="4" height="1" fill="var(--c-stone-dark)" />
            <rect x="56" y="54" width="3" height="1" fill="var(--c-stone-dark)" />
            <g className="sf-pumpkin">
              <rect x="66" y="58" width="6" height="5" fill="var(--c-pumpkin)" />
              <rect x="65" y="59" width="8" height="3" fill="var(--c-pumpkin)" />
              <rect x="68" y="57" width="2" height="1" fill="#5e8c68" />
              <rect x="67" y="60" width="1" height="1" fill="var(--c-moon)" />
              <rect x="70" y="60" width="1" height="1" fill="var(--c-moon)" />
              <rect x="68" y="61" width="2" height="1" fill="var(--c-moon)" />
            </g>
          </g>

          {/* 8. Front Parallax Fog Layer */}
          <g className="sf-fog-left">
            <g className="sf-fog-front" opacity="0.48">
              <rect x="-80" y="57" width="36" height="7" fill="var(--c-fog-front)" />
              <rect x="-72" y="54" width="20" height="3" fill="var(--c-fog-front)" />
              <rect x="-32" y="64" width="28" height="7" fill="var(--c-fog-front)" />
              <rect x="0" y="57" width="36" height="7" fill="var(--c-fog-front)" />
              <rect x="8" y="54" width="20" height="3" fill="var(--c-fog-front)" />
              <rect x="48" y="64" width="28" height="7" fill="var(--c-fog-front)" />
            </g>
          </g>
          <g className="sf-fog-right">
            <g className="sf-fog-back" opacity="0.44">
              <rect x="28" y="62" width="34" height="8" fill="var(--c-fog-front)" />
              <rect x="36" y="59" width="20" height="3" fill="var(--c-fog-front)" />
              <rect x="66" y="55" width="18" height="6" fill="var(--c-fog-front)" />
              <rect x="108" y="62" width="34" height="8" fill="var(--c-fog-front)" />
              <rect x="116" y="59" width="20" height="3" fill="var(--c-fog-front)" />
              <rect x="146" y="55" width="18" height="6" fill="var(--c-fog-front)" />
            </g>
          </g>
        </svg>

        <div className="sf-moon-wash" aria-hidden="true" />
        <div className="sf-none-fade" aria-hidden="true" />

        {machineState === 'timeout' && (
          <div className="sf-resting" aria-live="polite">
            <p className="sf-resting-title">The demo is resting</p>
            <p className="sf-resting-copy">
              Things took a little longer than usual. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sf-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        )}
      </div>

      <div className="sf-caption-bar">
        <div className="sf-caption">{caption}</div>
        <div className="sf-hint">Tap or drag to part the fog</div>
      </div>
    </div>
  );
}

export default SceneBFog;
