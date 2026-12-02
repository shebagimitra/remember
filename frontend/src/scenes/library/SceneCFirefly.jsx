import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import scenesManifest from '../sceneSpecs';
import './SceneCFirefly.css';

const FIREFLY_SPEC = scenesManifest.scenes.find((s) => s.id === 'firefly');

const FIREFLIES = [
  { id: 0, x: 18, y: 24, floatCls: 'sc-ff-float-0' },
  { id: 1, x: 32, y: 16, floatCls: 'sc-ff-float-1' },
  { id: 2, x: 54, y: 20, floatCls: 'sc-ff-float-0' },
  { id: 3, x: 66, y: 30, floatCls: 'sc-ff-float-1' },
  { id: 4, x: 24, y: 42, floatCls: 'sc-ff-float-1' },
  { id: 5, x: 60, y: 44, floatCls: 'sc-ff-float-0' }
];

const PUMPKIN_COORDS = [
  [16, 56],
  [27, 65],
  [64, 57]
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
  if (direction.scene !== 'firefly') {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'scene',
        message: `Expected scene "firefly", received "${String(direction.scene)}".`
      }
    };
  }
  if (!FIREFLY_SPEC.palettes.includes(direction.palette)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'palette',
        message: `Invalid palette "${String(direction.palette)}".`
      }
    };
  }
  if (!FIREFLY_SPEC.speeds.includes(direction.speed)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'speed',
        message: `Invalid speed "${String(direction.speed)}".`
      }
    };
  }
  if (!FIREFLY_SPEC.accessories.includes(direction.accessory)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'accessory',
        message: `Invalid accessory "${String(direction.accessory)}".`
      }
    };
  }
  if (!FIREFLY_SPEC.ghost_moods.includes(direction.ghost_mood)) {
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
  if (!Number.isInteger(cid) || cid < 0 || cid >= FIREFLY_SPEC.captions.length) {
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
 * Scene C: "The Firefly Burst" â€” Buffer Scene Component (C16)
 */
export function SceneCFirefly({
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

  const [machineState, setMachineState] = useState('playing');
  const [resolveVariant, setResolveVariant] = useState('');
  const [isCheering, setIsCheering] = useState(false);
  const [isPatient, setIsPatient] = useState(false);
  const [accessoryDropped, setAccessoryDropped] = useState(false);
  const [poppedFireflies, setPoppedFireflies] = useState(() => FIREFLIES.map(() => false));
  const [poppingPumpkin, setPoppingPumpkin] = useState(-1);
  const [confetti, setConfetti] = useState({ x: 40, y: 30, seq: 0 });
  const [flyGhostMode, setFlyGhostMode] = useState('idle'); // idle | flying | cameo

  const startedAtRef = useRef(Date.now());
  const stateRef = useRef(machineState);
  const outcomeRef = useRef(resolveOutcome);
  const ffTapCountRef = useRef(0);
  const flyTriggeredRef = useRef(false);
  const timersRef = useRef({ cheer: null, resolve: null, pk: null, respawns: [] });

  stateRef.current = machineState;
  outcomeRef.current = resolveOutcome;

  const clearAllTimers = useCallback(() => {
    if (timersRef.current.cheer) clearTimeout(timersRef.current.cheer);
    if (timersRef.current.resolve) clearTimeout(timersRef.current.resolve);
    if (timersRef.current.pk) clearTimeout(timersRef.current.pk);
    timersRef.current.respawns.forEach((id) => clearTimeout(id));
    timersRef.current = { cheer: null, resolve: null, pk: null, respawns: [] };
  }, []);

  useEffect(() => {
    if (!validation.ok && onError) {
      onError(validation.error);
    }
  }, [validation, onError]);

  const executeResolve = useCallback(
    (variant) => {
      if (stateRef.current !== 'playing') return;
      setMachineState('resolving');
      setResolveVariant(variant);

      const duration = prefersReducedMotion() ? 400 : 720;
      timersRef.current.resolve = setTimeout(() => {
        setMachineState('revealed');
        if (onResolved) onResolved(variant);
      }, duration);
    },
    [onResolved]
  );

  useEffect(() => {
    if (!validation.ok) return undefined;

    const intervalId = setInterval(() => {
      if (stateRef.current !== 'playing') return;
      const elapsed = Date.now() - startedAtRef.current;

      if (elapsed >= patientMs) {
        setIsPatient(true);
      }

      // C16: found and none resolve on the same schedule, with no user input needed.
      if (outcomeRef.current !== 'pending' && elapsed >= minPlayMs) {
        executeResolve(outcomeRef.current);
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
  }, [validation.ok, minPlayMs, patientMs, timeoutMs, executeResolve, clearAllTimers, onTimeout]);

  const triggerCheer = useCallback(() => {
    setIsCheering(true);
    if (timersRef.current.cheer) clearTimeout(timersRef.current.cheer);
    timersRef.current.cheer = setTimeout(() => {
      timersRef.current.cheer = null;
      setIsCheering(false);
    }, 620);
  }, []);

  const handlePopFirefly = (idx) => {
    if (machineState !== 'playing' || poppedFireflies[idx]) return;
    const ff = FIREFLIES[idx];
    setConfetti((c) => ({ x: ff.x, y: ff.y, seq: c.seq + 1 }));
    triggerCheer();

    ffTapCountRef.current += 1;
    if (ffTapCountRef.current >= 3 && !flyTriggeredRef.current) {
      flyTriggeredRef.current = true;
      setFlyGhostMode(prefersReducedMotion() ? 'cameo' : 'flying');
    }

    if (outcomeRef.current === 'found' && Date.now() - startedAtRef.current >= minPlayMs) {
      executeResolve('found');
      return;
    }

    setPoppedFireflies((prev) => prev.map((v, i) => (i === idx ? true : v)));
    const tid = setTimeout(() => {
      setPoppedFireflies((prev) => prev.map((v, i) => (i === idx ? false : v)));
    }, 2400);
    timersRef.current.respawns.push(tid);
  };

  const handlePopPumpkin = (idx) => {
    if (machineState !== 'playing') return;
    const [x, y] = PUMPKIN_COORDS[idx];
    setConfetti((c) => ({ x, y, seq: c.seq + 1 }));
    triggerCheer();

    setPoppingPumpkin(-1);
    requestAnimationFrame(() => setPoppingPumpkin(idx));
    if (timersRef.current.pk) clearTimeout(timersRef.current.pk);
    timersRef.current.pk = setTimeout(() => setPoppingPumpkin(-1), 400);

    if (outcomeRef.current === 'found' && Date.now() - startedAtRef.current >= minPlayMs) {
      executeResolve('found');
    }
  };

  if (!validation.ok) {
    return (
      <div className={`sc-root ${className}`.trim()} role="region" aria-label="Scene C resting">
        <div className="sc-viewport">
          <div className="sc-resting" aria-live="polite">
            <p className="sc-resting-title">The demo is resting</p>
            <p className="sc-resting-copy">
              Something didn't line up cleanly. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sc-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const { palette, speed, accessory, ghost_mood: mood, caption_id: captionId } = validation.value;
  const caption = FIREFLY_SPEC.captions[captionId];
  const controlsDisabled = machineState !== 'playing';
  const tipping = resolveVariant === 'none';

  return (
    <div
      className={`sc-root ${className}`.trim()}
      data-palette={palette}
      data-speed={speed}
      data-mood={mood}
      data-cheering={String(isCheering)}
      data-patient={String(isPatient)}
      data-resolve={resolveVariant}
    >
      <div className="sc-viewport">
        {FIREFLIES.map((ff, idx) => (
          <button
            key={ff.id}
            type="button"
            className={`sc-hitbox sc-hb-ff sc-hb-ff-${idx}`}
            disabled={controlsDisabled || poppedFireflies[idx]}
            aria-label={`Pop firefly ${idx + 1} into confetti`}
            onClick={() => handlePopFirefly(idx)}
          />
        ))}

        {[0, 1, 2].map((idx) => (
          <button
            key={idx}
            type="button"
            className={`sc-hitbox sc-hb-pk-${idx}`}
            disabled={controlsDisabled}
            aria-label={`Tap pumpkin ${idx + 1} to bounce and pop confetti`}
            onClick={() => handlePopPumpkin(idx)}
          />
        ))}

        <button
          type="button"
          className="sc-hitbox sc-hb-acc"
          disabled={controlsDisabled || accessory === 'none' || accessoryDropped}
          aria-label="Tap the ghost's accessory to knock it off for this replay"
          onClick={() => setAccessoryDropped(true)}
        />

        <svg
          className="sc-svg"
          viewBox="0 0 80 80"
          xmlns="http://www.w3.org/2000/svg"
          role="img"
          aria-label="A starry night sky over a pixel pumpkin patch with blinking fireflies and a cheerful ghost in a tiny party hat"
        >
          {/* 1. Sky */}
          <g>
            <rect x="0" y="0" width="80" height="47" fill="var(--c-sky)" />
            <rect x="8" y="8" width="1" height="1" fill="var(--c-moon)" opacity="0.7" />
            <rect x="26" y="6" width="1" height="1" fill="var(--c-moon)" opacity="0.85" />
            <rect x="44" y="10" width="1" height="1" fill="var(--c-moon)" opacity="0.7" />
            <rect x="58" y="6" width="1" height="1" fill="var(--c-moon)" opacity="0.9" />
            <rect x="70" y="12" width="1" height="1" fill="var(--c-moon)" opacity="0.75" />
            <rect x="38" y="24" width="1" height="1" fill="var(--c-moon)" opacity="0.5" />
            <rect x="13" y="9" width="4" height="1" fill="var(--c-moon)" />
            <rect x="12" y="10" width="2" height="4" fill="var(--c-moon)" />
            <rect x="13" y="14" width="4" height="1" fill="var(--c-moon)" />
            <rect x="0" y="38" width="34" height="9" fill="var(--c-hill)" />
            <rect x="6" y="36" width="20" height="2" fill="var(--c-hill)" />
            <rect x="46" y="39" width="34" height="8" fill="var(--c-hill)" />
            <rect x="54" y="37" width="18" height="2" fill="var(--c-hill)" />
            <rect x="0" y="44" width="80" height="1" fill="var(--c-bg)" opacity="0.55" />
            {[7, 21, 57, 71].map((x) => (
              <rect key={x} x={x} y="41" width="2" height="6" fill="var(--c-bg)" opacity="0.55" />
            ))}
          </g>

          {/* 1.5 Little background flying ghost (behind fireflies) */}
          <g
            className={`sc-fly-ghost ${
              flyGhostMode === 'flying'
                ? 'sc-flying'
                : flyGhostMode === 'cameo'
                  ? 'sc-cameo'
                  : ''
            }`}
          >
            <rect x="-5" y="25" width="1" height="1" fill="var(--c-firefly)" opacity="0.65" />
            <rect x="-2" y="23" width="1" height="1" fill="var(--c-confetti-2)" opacity="0.8" />
            <rect x="2" y="21" width="5" height="1" fill="var(--c-ghost-shade)" />
            <rect x="1" y="22" width="7" height="5" fill="var(--c-ghost-shade)" />
            <rect x="0" y="26" width="3" height="1" fill="var(--c-ghost-shade)" />
            <rect x="2" y="22" width="5" height="4" fill="var(--c-ghost)" />
            <rect x="1" y="26" width="2" height="1" fill="var(--c-ghost)" />
            <rect x="4" y="26" width="2" height="1" fill="var(--c-ghost)" />
            <rect x="5" y="23" width="1" height="2" fill="var(--c-eye)" />
            <rect x="7" y="23" width="1" height="2" fill="var(--c-eye)" />
            <rect x="4" y="25" width="1" height="1" fill="var(--c-blush)" />
          </g>

          {/* 2. Patch Ground */}
          <g>
            <rect x="0" y="47" width="80" height="33" fill="var(--c-ground)" />
            <rect x="4" y="62" width="26" height="2" fill="var(--c-vine)" opacity="0.75" />
            <rect x="28" y="63" width="6" height="1" fill="var(--c-vine)" opacity="0.75" />
            <rect x="50" y="65" width="24" height="2" fill="var(--c-vine)" opacity="0.75" />
            <rect x="44" y="66" width="7" height="1" fill="var(--c-vine)" opacity="0.75" />
            <rect x="14" y="73" width="22" height="1" fill="var(--c-vine)" opacity="0.6" />
          </g>

          {/* 3. Cheerful Two-Tone Ghost */}
          <g>
            <rect x="33" y="63" width="14" height="2" fill="var(--c-bg)" opacity="0.5" />
            <g className="sc-ghost-rig">
              {accessory === 'tiny_cape' && (
                <g className={`sc-acc ${accessoryDropped ? 'sc-dropped-cape' : ''}`}>
                  <rect x="31" y="54" width="18" height="7" fill="var(--c-acc-1)" />
                  <rect x="30" y="58" width="20" height="3" fill="var(--c-acc-1)" />
                </g>
              )}

              <rect x="37" y="48" width="6" height="1" fill="var(--c-ghost-shade)" />
              <rect x="37" y="49" width="8" height="1" fill="var(--c-ghost-shade)" />
              <rect x="35" y="50" width="10" height="1" fill="var(--c-ghost-shade)" />
              <rect x="35" y="51" width="11" height="1" fill="var(--c-ghost-shade)" />
              <rect x="34" y="52" width="12" height="6" fill="var(--c-ghost-shade)" />
              <rect x="33" y="58" width="14" height="2" fill="var(--c-ghost-shade)" />
              <rect x="33" y="60" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="36" y="60" width="8" height="1" fill="var(--c-ghost-shade)" />
              <rect x="45" y="60" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="37" y="61" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="41" y="61" width="2" height="1" fill="var(--c-ghost-shade)" />

              <rect x="37" y="49" width="5" height="1" fill="var(--c-ghost)" />
              <rect x="37" y="50" width="6" height="1" fill="var(--c-ghost)" />
              <rect x="36" y="51" width="7" height="2" fill="var(--c-ghost)" />
              <rect x="35" y="53" width="8" height="5" fill="var(--c-ghost)" />
              <rect x="35" y="58" width="7" height="1" fill="var(--c-ghost)" />
              <rect x="36" y="59" width="3" height="1" fill="var(--c-ghost)" />
              <rect x="40" y="59" width="2" height="1" fill="var(--c-ghost)" />

              {tipping ? (
                <g>
                  <rect x="46" y="48" width="2" height="5" fill="var(--c-ghost-shade)" />
                  <rect x="45" y="46" width="2" height="3" fill="var(--c-ghost)" />
                </g>
              ) : isCheering ? (
                <g>
                  <rect x="32" y="52" width="2" height="4" fill="var(--c-ghost-shade)" />
                  <rect x="31" y="50" width="2" height="3" fill="var(--c-ghost)" />
                  <rect x="46" y="52" width="2" height="4" fill="var(--c-ghost-shade)" />
                  <rect x="47" y="50" width="2" height="3" fill="var(--c-ghost)" />
                </g>
              ) : null}

              {isCheering ? (
                <g>
                  <rect x="36" y="52" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="40" y="52" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="36" y="52" width="1" height="1" fill="var(--c-firefly-glow)" />
                  <rect x="40" y="52" width="1" height="1" fill="var(--c-firefly-glow)" />
                  <rect x="35" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="57" width="2" height="1" fill="var(--c-eye)" />
                </g>
              ) : mood === 'cheerful' ? (
                <g>
                  <rect x="36" y="53" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="37" y="52" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="40" y="52" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="41" y="53" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="35" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="57" width="2" height="1" fill="var(--c-eye)" />
                </g>
              ) : mood === 'sleepy' ? (
                <g>
                  <rect x="36" y="54" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="40" y="54" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="35" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="57" width="2" height="1" fill="var(--c-eye)" />
                </g>
              ) : mood === 'shy' ? (
                <g>
                  <rect x="36" y="53" width="2" height="2" fill="var(--c-eye)" />
                  <rect x="40" y="53" width="2" height="2" fill="var(--c-eye)" />
                  <rect x="35" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="56" width="2" height="1" fill="var(--c-blush)" />
                </g>
              ) : (
                <g>
                  <rect x="36" y="52" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="40" y="54" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="35" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="57" width="3" height="1" fill="var(--c-eye)" />
                </g>
              )}

              {accessory === 'party_hat' && (
                <g className={`sc-acc sc-hat-tip ${accessoryDropped ? 'sc-dropped-head' : ''}`}>
                  <rect x="39" y="41" width="2" height="1" fill="var(--c-acc-2)" />
                  <rect x="39" y="42" width="2" height="2" fill="var(--c-acc-1)" />
                  <rect x="38" y="44" width="4" height="2" fill="var(--c-acc-2)" />
                  <rect x="37" y="46" width="6" height="2" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'scarf' && (
                <g className={`sc-acc ${accessoryDropped ? 'sc-dropped-neck' : ''}`}>
                  <rect x="34" y="58" width="12" height="2" fill="var(--c-acc-1)" />
                  <rect x="36" y="58" width="2" height="2" fill="var(--c-acc-2)" />
                  <rect x="41" y="58" width="2" height="2" fill="var(--c-acc-2)" />
                  <rect x="43" y="60" width="2" height="2" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'bandage_cap' && (
                <g className={`sc-acc sc-hat-tip ${accessoryDropped ? 'sc-dropped-head' : ''}`}>
                  <rect x="36" y="47" width="8" height="2" fill="var(--c-acc-2)" />
                  <rect x="37" y="46" width="6" height="1" fill="var(--c-acc-2)" />
                  <rect x="38" y="47" width="4" height="1" fill="var(--c-acc-1)" />
                  <rect x="39" y="46" width="2" height="3" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'tiny_cape' && (
                <g className={`sc-acc ${accessoryDropped ? 'sc-dropped-cape' : ''}`}>
                  <rect x="38" y="58" width="4" height="1" fill="var(--c-acc-2)" />
                  <rect x="39" y="59" width="2" height="1" fill="var(--c-acc-2)" />
                </g>
              )}
            </g>
          </g>

          {/* 4. Pumpkins */}
          <g className={`sc-pk-wrap ${poppingPumpkin === 0 ? 'sc-popping' : ''}`}>
            <g className="sc-pk-bob-a">
              <rect x="11" y="57" width="10" height="7" fill="var(--c-pumpkin)" />
              <rect x="10" y="58" width="12" height="5" fill="var(--c-pumpkin)" />
              <rect x="19" y="58" width="2" height="5" fill="var(--c-pumpkin-dark)" />
              <rect x="15" y="55" width="2" height="2" fill="var(--c-vine)" />
              <rect className="sc-pk-face" x="13" y="59" width="2" height="1" fill="var(--c-firefly)" />
              <rect className="sc-pk-face" x="17" y="59" width="2" height="1" fill="var(--c-firefly)" />
              <rect className="sc-pk-face" x="14" y="61" width="4" height="1" fill="var(--c-firefly)" />
            </g>
          </g>

          <g className={`sc-pk-wrap ${poppingPumpkin === 1 ? 'sc-popping' : ''}`}>
            <g className="sc-pk-bob-b">
              <rect x="23" y="66" width="8" height="6" fill="var(--c-pumpkin)" />
              <rect x="22" y="67" width="10" height="4" fill="var(--c-pumpkin)" />
              <rect x="29" y="67" width="2" height="4" fill="var(--c-pumpkin-dark)" />
              <rect x="26" y="65" width="2" height="1" fill="var(--c-vine)" />
              <rect className="sc-pk-face" x="25" y="68" width="1" height="1" fill="var(--c-firefly)" />
              <rect className="sc-pk-face" x="28" y="68" width="1" height="1" fill="var(--c-firefly)" />
              <rect className="sc-pk-face" x="26" y="70" width="2" height="1" fill="var(--c-firefly)" />
            </g>
          </g>

          <g className={`sc-pk-wrap ${poppingPumpkin === 2 ? 'sc-popping' : ''}`}>
            <g className="sc-pk-bob-b">
              <rect x="59" y="58" width="10" height="7" fill="var(--c-pumpkin)" />
              <rect x="58" y="59" width="12" height="5" fill="var(--c-pumpkin)" />
              <rect x="67" y="59" width="2" height="5" fill="var(--c-pumpkin-dark)" />
              <rect x="63" y="56" width="2" height="2" fill="var(--c-vine)" />
              <rect className="sc-pk-face" x="61" y="60" width="2" height="1" fill="var(--c-firefly)" />
              <rect className="sc-pk-face" x="65" y="60" width="2" height="1" fill="var(--c-firefly)" />
              <rect className="sc-pk-face" x="62" y="62" width="4" height="1" fill="var(--c-firefly)" />
            </g>
          </g>

          {/* 5. 6 Fireflies (in front of flying ghost) */}
          {FIREFLIES.map((ff, idx) => (
            <g key={ff.id} className={`sc-ff sc-ff-${idx} ${poppedFireflies[idx] ? 'sc-popped' : ''}`}>
              <g className={ff.floatCls}>
                <rect className="sc-ff-halo" x={ff.x - 1} y={ff.y - 1} width="3" height="3" fill="var(--c-firefly)" opacity="0.45" />
                <rect x={ff.x} y={ff.y} width="1" height="1" fill="var(--c-firefly-glow)" />
              </g>
            </g>
          ))}

          {/* 6. 3-Frame Confetti Burst */}
          {confetti.seq > 0 && (
            <g key={confetti.seq} className="sc-confetti sc-active" transform={`translate(${confetti.x}, ${confetti.y})`}>
              <g className="sc-cf-0">
                <rect x="-2" y="-2" width="1" height="1" fill="var(--c-confetti-1)" />
                <rect x="1" y="-2" width="1" height="1" fill="var(--c-confetti-2)" />
                <rect x="-2" y="1" width="1" height="1" fill="var(--c-confetti-3)" />
                <rect x="1" y="1" width="1" height="1" fill="var(--c-firefly-glow)" />
              </g>
              <g className="sc-cf-1">
                <rect x="-4" y="-4" width="2" height="1" fill="var(--c-confetti-1)" />
                <rect x="3" y="-3" width="1" height="2" fill="var(--c-confetti-2)" />
                <rect x="-4" y="3" width="1" height="2" fill="var(--c-confetti-3)" />
                <rect x="3" y="3" width="2" height="1" fill="var(--c-confetti-1)" />
                <rect x="0" y="-5" width="1" height="1" fill="var(--c-firefly-glow)" />
              </g>
              <g className="sc-cf-2">
                <rect x="-6" y="-5" width="1" height="1" fill="var(--c-confetti-1)" />
                <rect x="5" y="-4" width="1" height="1" fill="var(--c-confetti-2)" />
                <rect x="-5" y="5" width="1" height="1" fill="var(--c-confetti-3)" />
                <rect x="5" y="5" width="1" height="1" fill="var(--c-confetti-2)" />
                <rect x="0" y="-7" width="1" height="1" fill="var(--c-confetti-3)" />
              </g>
            </g>
          )}
        </svg>

        <div className="sc-burst-layer" aria-hidden="true">
          <div className="sc-burst-circle" />
        </div>
        <div className="sc-none-fade" aria-hidden="true" />

        {machineState === 'timeout' && (
          <div className="sc-resting" aria-live="polite">
            <p className="sc-resting-title">The demo is resting</p>
            <p className="sc-resting-copy">
              Things took a little longer than usual. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sc-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        )}
      </div>

      <div className="sc-caption-bar">
        <div className="sc-caption">{caption}</div>
        <div className="sc-hint">Tap fireflies or pumpkins to pop confetti</div>
      </div>
    </div>
  );
}

export default SceneCFirefly;
