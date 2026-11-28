import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import scenesManifest from '../../assets/scenes/scenes.json';
import './SceneALantern.css';

const LANTERN_SPEC = scenesManifest.scenes.find((s) => s.id === 'lantern');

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
  if (direction.scene !== 'lantern') {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'scene',
        message: `Expected scene "lantern", received "${String(direction.scene)}".`
      }
    };
  }
  if (!LANTERN_SPEC.palettes.includes(direction.palette)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'palette',
        message: `Invalid palette "${String(direction.palette)}".`
      }
    };
  }
  if (!LANTERN_SPEC.speeds.includes(direction.speed)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'speed',
        message: `Invalid speed "${String(direction.speed)}".`
      }
    };
  }
  if (!LANTERN_SPEC.accessories.includes(direction.accessory)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'accessory',
        message: `Invalid accessory "${String(direction.accessory)}".`
      }
    };
  }
  if (!LANTERN_SPEC.ghost_moods.includes(direction.ghost_mood)) {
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
  if (!Number.isInteger(cid) || cid < 0 || cid >= LANTERN_SPEC.captions.length) {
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
 * Scene A: "The Lantern" — Buffer Scene Component (C16)
 *
 * Props:
 * - direction: RevealDirection ({ scene: 'lantern', palette, speed, accessory, ghost_mood, caption_id })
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
export function SceneALantern({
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
  const [warmthStep, setWarmthStep] = useState(0);             // 0 | 1 | 2 | 3
  const [isHolding, setIsHolding] = useState(false);
  const [isPatient, setIsPatient] = useState(false);
  const [moonUp, setMoonUp] = useState(true);
  const [accessoryDropped, setAccessoryDropped] = useState(false);
  const [gourdHop, setGourdHop] = useState(false);

  const startedAtRef = useRef(Date.now());
  const stateRef = useRef(machineState);
  const warmthRef = useRef(warmthStep);
  const holdingRef = useRef(isHolding);
  const outcomeRef = useRef(resolveOutcome);
  const timersRef = useRef({
    hold: [],
    settle: null,
    foundPeak: null,
    midInteraction: null,
    resolve: null
  });

  stateRef.current = machineState;
  warmthRef.current = warmthStep;
  holdingRef.current = isHolding;
  outcomeRef.current = resolveOutcome;

  const clearHoldTimers = useCallback(() => {
    timersRef.current.hold.forEach((id) => clearTimeout(id));
    timersRef.current.hold = [];
    if (timersRef.current.foundPeak) {
      clearTimeout(timersRef.current.foundPeak);
      timersRef.current.foundPeak = null;
    }
  }, []);

  const clearAllTimers = useCallback(() => {
    clearHoldTimers();
    if (timersRef.current.settle) clearTimeout(timersRef.current.settle);
    if (timersRef.current.midInteraction) clearTimeout(timersRef.current.midInteraction);
    if (timersRef.current.resolve) clearTimeout(timersRef.current.resolve);
    timersRef.current.settle = null;
    timersRef.current.midInteraction = null;
    timersRef.current.resolve = null;
  }, [clearHoldTimers]);

  // Report typed error if RevealDirection is invalid
  useEffect(() => {
    if (!validation.ok && onError) {
      onError(validation.error);
    }
  }, [validation, onError]);

  const executeResolve = useCallback(
    (variant) => {
      if (stateRef.current !== 'playing') return;
      clearHoldTimers();
      setMachineState('resolving');
      setIsHolding(false);
      setResolveVariant(variant);
      setWarmthStep(variant === 'found' ? 3 : 1);

      const duration = prefersReducedMotion() ? 400 : 720;
      timersRef.current.resolve = setTimeout(() => {
        setMachineState('revealed');
        if (onResolved) onResolved(variant);
      }, duration);
    },
    [clearHoldTimers, onResolved]
  );

  // When resolveOutcome === 'found' is loaded, holding the lantern to peak warmth smoothly reveals
  const scheduleFoundRevealIfReady = useCallback(() => {
    if (stateRef.current !== 'playing') return;
    if (outcomeRef.current !== 'found') return;
    if (!holdingRef.current || warmthRef.current < 3) return;
    if (Date.now() - startedAtRef.current < minPlayMs) return;

    if (!timersRef.current.foundPeak) {
      timersRef.current.foundPeak = setTimeout(() => {
        timersRef.current.foundPeak = null;
        if (
          stateRef.current === 'playing' &&
          outcomeRef.current === 'found' &&
          holdingRef.current &&
          warmthRef.current === 3
        ) {
          executeResolve('found');
        }
      }, 260);
    }
  }, [executeResolve, minPlayMs]);

  // Lifecycle clock: 2s min play, 6s patient idle, 12s hard timeout, none resolve queueing
  useEffect(() => {
    if (!validation.ok) return undefined;

    const intervalId = setInterval(() => {
      if (stateRef.current !== 'playing') return;
      const elapsed = Date.now() - startedAtRef.current;

      if (elapsed >= patientMs) {
        setIsPatient(true);
      }

      if (outcomeRef.current === 'found' && elapsed >= minPlayMs) {
        scheduleFoundRevealIfReady();
      }

      if (outcomeRef.current === 'none' && elapsed >= minPlayMs) {
        if (holdingRef.current) {
          if (!timersRef.current.midInteraction) {
            timersRef.current.midInteraction = setTimeout(() => {
              timersRef.current.midInteraction = null;
              if (stateRef.current === 'playing' && outcomeRef.current === 'none') {
                executeResolve('none');
              }
            }, 300);
          }
        } else {
          executeResolve('none');
        }
      }

      if (elapsed >= timeoutMs) {
        clearAllTimers();
        setIsHolding(false);
        setWarmthStep(0);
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
    scheduleFoundRevealIfReady,
    executeResolve,
    clearAllTimers,
    onTimeout
  ]);

  // Lantern press & hold (pointer + keyboard)
  const startHold = useCallback(() => {
    if (stateRef.current !== 'playing') return;

    if (prefersReducedMotion()) {
      if (outcomeRef.current === 'found' && Date.now() - startedAtRef.current >= minPlayMs) {
        setWarmthStep(3);
        executeResolve('found');
        return;
      }
      setWarmthStep((prev) => {
        const next = prev === 0 ? 2 : 0;
        if (timersRef.current.settle) clearTimeout(timersRef.current.settle);
        if (next > 0) {
          timersRef.current.settle = setTimeout(() => setWarmthStep(0), 900);
        }
        return next;
      });
      return;
    }

    if (holdingRef.current) return;
    setIsHolding(true);
    holdingRef.current = true;
    if (timersRef.current.settle) {
      clearTimeout(timersRef.current.settle);
      timersRef.current.settle = null;
    }

    clearHoldTimers();
    setWarmthStep((w) => Math.max(1, w));
    timersRef.current.hold.push(
      setTimeout(() => {
        if (holdingRef.current) setWarmthStep(2);
      }, 320),
      setTimeout(() => {
        if (holdingRef.current) {
          setWarmthStep(3);
          warmthRef.current = 3;
          scheduleFoundRevealIfReady();
        }
      }, 720)
    );
  }, [clearHoldTimers, executeResolve, minPlayMs, scheduleFoundRevealIfReady]);

  const endHold = useCallback(() => {
    if (!holdingRef.current) return;
    setIsHolding(false);
    holdingRef.current = false;
    clearHoldTimers();

    const stepDelay = outcomeRef.current === 'none' ? 80 : 180;
    const stepDown = () => {
      if (holdingRef.current) return;
      setWarmthStep((prev) => {
        const next = Math.max(0, prev - 1);
        if (next > 0) {
          timersRef.current.settle = setTimeout(stepDown, stepDelay);
        }
        return next;
      });
    };
    timersRef.current.settle = setTimeout(stepDown, stepDelay);
  }, [clearHoldTimers]);

  const handleLanternKeyDown = (e) => {
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault();
      if (!e.repeat) startHold();
    }
  };

  const handleLanternKeyUp = (e) => {
    if (e.key === ' ' || e.key === 'Enter') {
      e.preventDefault();
      endHold();
    }
  };

  const handleShelfClick = () => {
    if (machineState !== 'playing') return;
    setGourdHop(false);
    requestAnimationFrame(() => setGourdHop(true));
  };

  // Invalid RevealDirection -> friendly resting state (never silent default)
  if (!validation.ok) {
    return (
      <div className={`sl-root ${className}`.trim()} role="region" aria-label="Scene A resting">
        <div className="sl-viewport">
          <div className="sl-resting" aria-live="polite">
            <p className="sl-resting-title">The demo is resting</p>
            <p className="sl-resting-copy">
              Something didn't line up cleanly. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sl-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const { palette, speed, accessory, ghost_mood: mood, caption_id: captionId } = validation.value;
  const caption = LANTERN_SPEC.captions[captionId];
  const perked = isHolding || warmthStep > 0;
  const controlsDisabled = machineState !== 'playing';
  const accessoryDisabled = controlsDisabled || accessory === 'none' || accessoryDropped;

  return (
    <div
      className={`sl-root ${className}`.trim()}
      data-palette={palette}
      data-speed={speed}
      data-mood={mood}
      data-warmth={String(warmthStep)}
      data-holding={String(isHolding)}
      data-patient={String(isPatient)}
      data-resolve={resolveVariant}
      data-moon={moonUp ? 'up' : 'down'}
    >
      <div className="sl-viewport">
        <div className="sl-pips" aria-hidden="true">
          <span className="sl-pip" />
          <span className="sl-pip" />
          <span className="sl-pip" />
        </div>

        <div className="sl-warmth-wash" aria-hidden="true" />

        <button
          type="button"
          className="sl-hitbox sl-hitbox-lantern"
          disabled={controlsDisabled}
          aria-label="Press and hold the hanging lantern to warm the room"
          aria-pressed={isHolding}
          onPointerDown={(e) => {
            if (e.button !== undefined && e.button !== 0) return;
            try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_) {}
            startHold();
          }}
          onPointerUp={endHold}
          onPointerCancel={endHold}
          onLostPointerCapture={endHold}
          onKeyDown={handleLanternKeyDown}
          onKeyUp={handleLanternKeyUp}
          onBlur={endHold}
        />

        <button
          type="button"
          className="sl-hitbox sl-hitbox-window"
          disabled={controlsDisabled}
          aria-label="Toggle the moon up or down in the window"
          aria-pressed={!moonUp}
          onClick={() => setMoonUp((up) => !up)}
        />

        <button
          type="button"
          className="sl-hitbox sl-hitbox-shelf"
          disabled={controlsDisabled}
          aria-label="Poke the tiny pumpkin on the wall shelf"
          onClick={handleShelfClick}
        />

        <button
          type="button"
          className="sl-hitbox sl-hitbox-accessory"
          disabled={accessoryDisabled}
          aria-label="Tap the ghost's accessory to knock it off for this replay"
          onClick={() => setAccessoryDropped(true)}
        />

        <svg
          className="sl-svg"
          viewBox="0 0 80 80"
          xmlns="http://www.w3.org/2000/svg"
          role="img"
          aria-label="A quiet dark room with a hanging lantern in the center and a tiny ghost sitting below it"
        >
          <defs>
            <clipPath id="slWindowClip">
              <rect x="7" y="15" width="12" height="20" />
            </clipPath>
          </defs>

          {/* 1. Room Background */}
          <g>
            <rect x="0" y="0" width="80" height="55" fill="var(--c-wall)" />
            <rect x="0" y="0" width="80" height="3" fill="var(--c-bg)" />
            <rect x="10" y="3" width="2" height="52" fill="var(--c-bg)" opacity="0.25" />
            <rect x="26" y="3" width="2" height="52" fill="var(--c-bg)" opacity="0.25" />
            <rect x="52" y="3" width="2" height="52" fill="var(--c-bg)" opacity="0.25" />
            <rect x="68" y="3" width="2" height="52" fill="var(--c-bg)" opacity="0.25" />

            {/* Window */}
            <rect x="5" y="13" width="16" height="24" fill="var(--c-wood)" />
            <rect x="7" y="15" width="12" height="20" fill="var(--c-sky)" />
            <g clipPath="url(#slWindowClip)">
              <rect x="9" y="18" width="1" height="1" fill="var(--c-moon)" opacity="0.8" />
              <rect x="11" y="22" width="1" height="1" fill="var(--c-moon)" opacity="0.55" />
              <g className="sl-extra-stars">
                <rect x="15" y="17" width="1" height="1" fill="var(--c-moon)" />
                <rect x="17" y="21" width="1" height="1" fill="var(--c-moon)" opacity="0.7" />
                <rect x="9" y="29" width="1" height="1" fill="var(--c-moon)" opacity="0.6" />
                <rect x="16" y="28" width="1" height="1" fill="var(--c-moon)" opacity="0.8" />
              </g>
              <g className="sl-moon">
                <rect x="14" y="17" width="3" height="1" fill="var(--c-moon)" />
                <rect x="13" y="18" width="2" height="2" fill="var(--c-moon)" />
                <rect x="14" y="20" width="3" height="1" fill="var(--c-moon)" />
              </g>
            </g>
            <rect x="12" y="15" width="2" height="20" fill="var(--c-wood)" />
            <rect x="7" y="24" width="12" height="2" fill="var(--c-wood)" />
            <rect x="4" y="37" width="18" height="2" fill="var(--c-metal)" />

            {/* Shelf */}
            <rect x="58" y="33" width="17" height="2" fill="var(--c-wood)" />
            <rect x="60" y="35" width="2" height="2" fill="var(--c-bg)" />
            <rect x="71" y="35" width="2" height="2" fill="var(--c-bg)" />
            <rect x="60" y="27" width="3" height="6" fill="var(--c-metal)" />
            <rect x="63" y="28" width="2" height="5" fill="var(--c-acc-1)" opacity="0.8" />
            <rect x="65" y="29" width="2" height="4" fill="var(--c-wall-lit)" />
            <g
              className={`sl-gourd ${gourdHop ? 'sl-hop' : ''}`}
              onAnimationEnd={() => setGourdHop(false)}
            >
              <rect x="69" y="29" width="4" height="4" fill="var(--c-glow)" opacity="0.85" />
              <rect x="70" y="28" width="2" height="1" fill="var(--c-metal)" />
              <rect x="70" y="30" width="1" height="1" fill="var(--c-flame)" opacity="0.7" />
            </g>

            {/* Floor & Rug */}
            <rect x="0" y="54" width="80" height="2" fill="var(--c-wood)" />
            <rect x="0" y="56" width="80" height="24" fill="var(--c-floor)" />
            <rect x="0" y="61" width="80" height="1" fill="var(--c-bg)" opacity="0.55" />
            <rect x="0" y="68" width="80" height="1" fill="var(--c-bg)" opacity="0.55" />
            <rect x="0" y="75" width="80" height="1" fill="var(--c-bg)" opacity="0.55" />
            <rect x="22" y="63" width="36" height="10" fill="var(--c-wood)" />
            <rect x="24" y="64" width="32" height="8" fill="var(--c-wall-lit)" />
            <rect x="26" y="65" width="28" height="6" fill="var(--c-wood)" opacity="0.7" />
            <rect x="21" y="64" width="1" height="1" fill="var(--c-metal)" />
            <rect x="21" y="67" width="1" height="1" fill="var(--c-metal)" />
            <rect x="21" y="70" width="1" height="1" fill="var(--c-metal)" />
            <rect x="58" y="64" width="1" height="1" fill="var(--c-metal)" />
            <rect x="58" y="67" width="1" height="1" fill="var(--c-metal)" />
            <rect x="58" y="70" width="1" height="1" fill="var(--c-metal)" />
          </g>

          {/* 2. 3-Step Pixel Glow */}
          <g opacity="0.28">
            <rect x="29" y="16" width="22" height="18" fill="var(--c-wall-lit)" />
            <rect x="31" y="14" width="18" height="22" fill="var(--c-wall-lit)" />
            <rect x="33" y="18" width="14" height="14" fill="var(--c-glow)" opacity="0.28" />
            <rect x="28" y="64" width="24" height="7" fill="var(--c-glow)" opacity="0.16" />
          </g>
          <g className="sl-glow-1">
            <rect x="24" y="11" width="32" height="28" fill="var(--c-wall-lit)" opacity="0.65" />
            <rect x="28" y="15" width="24" height="20" fill="var(--c-glow)" opacity="0.3" />
            <rect x="32" y="18" width="16" height="14" fill="var(--c-flame)" opacity="0.24" />
            <rect x="25" y="63" width="30" height="9" fill="var(--c-glow)" opacity="0.24" />
          </g>
          <g className="sl-glow-2">
            <rect x="16" y="6" width="48" height="40" fill="var(--c-glow)" opacity="0.18" />
            <rect x="22" y="10" width="36" height="30" fill="var(--c-glow)" opacity="0.26" />
            <rect x="28" y="15" width="24" height="20" fill="var(--c-flame)" opacity="0.26" />
            <rect x="20" y="61" width="40" height="12" fill="var(--c-glow)" opacity="0.28" />
          </g>
          <g className="sl-glow-3">
            <rect x="4" y="3" width="72" height="51" fill="var(--c-glow)" opacity="0.16" />
            <rect x="12" y="6" width="56" height="44" fill="var(--c-glow)" opacity="0.22" />
            <rect x="22" y="11" width="36" height="30" fill="var(--c-flame)" opacity="0.28" />
            <rect x="12" y="58" width="56" height="18" fill="var(--c-glow)" opacity="0.24" />
          </g>

          {/* 3. Hanging Lantern & 2-Frame Flame */}
          <g className="sl-lantern-rig">
            <rect x="38" y="0" width="4" height="2" fill="var(--c-metal)" />
            <rect x="39" y="2" width="2" height="2" fill="var(--c-metal)" />
            <rect x="40" y="4" width="1" height="2" fill="var(--c-metal)" />
            <rect x="39" y="6" width="2" height="2" fill="var(--c-metal)" />
            <rect x="40" y="8" width="1" height="2" fill="var(--c-metal)" />
            <rect x="38" y="10" width="4" height="2" fill="var(--c-metal)" />
            <rect x="36" y="12" width="8" height="2" fill="var(--c-metal)" />
            <rect x="33" y="14" width="14" height="2" fill="var(--c-metal)" />
            <rect x="35" y="14" width="10" height="1" fill="var(--c-ghost-shade)" opacity="0.35" />
            <rect x="34" y="16" width="12" height="15" fill="var(--c-bg)" opacity="0.72" />
            <rect x="35" y="17" width="10" height="13" fill="var(--c-glow)" opacity="0.26" />
            <rect x="35" y="18" width="1" height="6" fill="var(--c-flame-core)" opacity="0.4" />
            <rect x="38" y="29" width="4" height="2" fill="var(--c-metal)" />

            <g className="sl-flame-scaler">
              <g className="sl-flame-0">
                <rect x="39" y="21" width="1" height="2" fill="var(--c-glow)" />
                <rect x="38" y="23" width="4" height="2" fill="var(--c-glow)" />
                <rect x="37" y="25" width="6" height="3" fill="var(--c-flame)" />
                <rect x="38" y="28" width="4" height="1" fill="var(--c-glow)" />
                <rect x="39" y="24" width="2" height="3" fill="var(--c-flame-core)" />
              </g>
              <g className="sl-flame-1">
                <rect x="40" y="20" width="1" height="2" fill="var(--c-glow)" />
                <rect x="38" y="22" width="4" height="3" fill="var(--c-glow)" />
                <rect x="37" y="25" width="6" height="3" fill="var(--c-flame)" />
                <rect x="38" y="28" width="4" height="1" fill="var(--c-glow)" />
                <rect x="39" y="24" width="2" height="3" fill="var(--c-flame-core)" />
              </g>
            </g>

            <g className="sl-embers">
              <rect x="30" y="20" width="1" height="1" fill="var(--c-flame)" />
              <rect x="49" y="22" width="1" height="1" fill="var(--c-flame-core)" />
              <rect x="34" y="12" width="1" height="1" fill="var(--c-glow)" />
              <rect x="46" y="14" width="1" height="1" fill="var(--c-flame)" />
            </g>

            <rect x="33" y="16" width="1" height="15" fill="var(--c-metal)" />
            <rect x="46" y="16" width="1" height="15" fill="var(--c-metal)" />
            <rect x="33" y="31" width="14" height="2" fill="var(--c-metal)" />
            <rect x="35" y="33" width="10" height="1" fill="var(--c-metal)" />
            <rect x="39" y="34" width="2" height="2" fill="var(--c-metal)" />
          </g>

          {/* 4. Cute Two-Tone Ghost */}
          <g>
            <rect x="33" y="65" width="14" height="2" fill="var(--c-bg)" opacity="0.55" />
            <g className="sl-ghost-rig">
              {accessory === 'tiny_cape' && (
                <g className={`sl-acc ${accessoryDropped ? 'sl-dropped-cape' : ''}`}>
                  <rect x="31" y="56" width="18" height="7" fill="var(--c-acc-1)" />
                  <rect x="30" y="60" width="20" height="3" fill="var(--c-acc-1)" />
                  <rect x="31" y="62" width="18" height="1" fill="var(--c-bg)" opacity="0.3" />
                </g>
              )}

              {/* Outer lavender cloak */}
              <rect x="37" y="50" width="6" height="1" fill="var(--c-ghost-shade)" />
              <rect x="37" y="51" width="8" height="1" fill="var(--c-ghost-shade)" />
              <rect x="35" y="52" width="10" height="1" fill="var(--c-ghost-shade)" />
              <rect x="35" y="53" width="11" height="1" fill="var(--c-ghost-shade)" />
              <rect x="34" y="54" width="12" height="6" fill="var(--c-ghost-shade)" />
              <rect x="33" y="60" width="14" height="2" fill="var(--c-ghost-shade)" />
              <rect x="33" y="62" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="36" y="62" width="8" height="1" fill="var(--c-ghost-shade)" />
              <rect x="45" y="62" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="37" y="63" width="2" height="1" fill="var(--c-ghost-shade)" />
              <rect x="41" y="63" width="2" height="1" fill="var(--c-ghost-shade)" />

              {/* Warm cream face/center */}
              <rect x="37" y="51" width="5" height="1" fill="var(--c-ghost)" />
              <rect x="37" y="52" width="6" height="1" fill="var(--c-ghost)" />
              <rect x="36" y="53" width="7" height="2" fill="var(--c-ghost)" />
              <rect x="35" y="55" width="8" height="5" fill="var(--c-ghost)" />
              <rect x="35" y="60" width="7" height="1" fill="var(--c-ghost)" />
              <rect x="36" y="61" width="3" height="1" fill="var(--c-ghost)" />
              <rect x="40" y="61" width="2" height="1" fill="var(--c-ghost)" />
              <rect x="36" y="62" width="2" height="1" fill="var(--c-ghost)" />
              <rect x="40" y="62" width="2" height="1" fill="var(--c-ghost)" />

              {/* Arms */}
              {resolveVariant === 'none' ? (
                <g>
                  <rect x="46" y="54" width="2" height="4" fill="var(--c-ghost-shade)" />
                  <rect x="47" y="52" width="2" height="3" fill="var(--c-ghost)" />
                </g>
              ) : perked ? (
                <g>
                  <rect x="32" y="56" width="2" height="3" fill="var(--c-ghost-shade)" />
                  <rect x="31" y="55" width="2" height="2" fill="var(--c-ghost)" />
                  <rect x="46" y="56" width="2" height="3" fill="var(--c-ghost-shade)" />
                  <rect x="47" y="55" width="2" height="2" fill="var(--c-ghost)" />
                </g>
              ) : null}

              {/* Faces */}
              {mood === 'sleepy' && !perked && (
                <g>
                  <rect x="36" y="56" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="40" y="56" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="35" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="59" width="2" height="1" fill="var(--c-eye)" opacity="0.8" />
                </g>
              )}
              {mood === 'shy' && !perked && (
                <g>
                  <rect x="36" y="55" width="2" height="2" fill="var(--c-eye)" />
                  <rect x="40" y="55" width="2" height="2" fill="var(--c-eye)" />
                  <rect x="35" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="58" width="2" height="1" fill="var(--c-blush)" />
                </g>
              )}
              {mood === 'cheerful' && !perked && (
                <g>
                  <rect x="36" y="55" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="37" y="54" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="40" y="54" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="41" y="55" width="1" height="1" fill="var(--c-eye)" />
                  <rect x="35" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="59" width="2" height="1" fill="var(--c-eye)" />
                </g>
              )}
              {mood === 'cheeky' && !perked && (
                <g>
                  <rect x="36" y="54" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="40" y="56" width="2" height="1" fill="var(--c-eye)" />
                  <rect x="35" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="59" width="3" height="1" fill="var(--c-eye)" />
                </g>
              )}
              {perked && (
                <g>
                  <rect x="36" y="54" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="40" y="54" width="2" height="3" fill="var(--c-eye)" />
                  <rect x="36" y="54" width="1" height="1" fill="var(--c-flame-core)" opacity="0.7" />
                  <rect x="40" y="54" width="1" height="1" fill="var(--c-flame-core)" opacity="0.7" />
                  <rect x="35" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="41" y="58" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="38" y="59" width="2" height="1" fill="var(--c-eye)" />
                </g>
              )}

              {/* Accessories */}
              {accessory === 'scarf' && (
                <g className={`sl-acc ${accessoryDropped ? 'sl-dropped-neck' : ''}`}>
                  <rect x="34" y="60" width="12" height="2" fill="var(--c-acc-1)" />
                  <rect x="36" y="60" width="2" height="2" fill="var(--c-acc-2)" />
                  <rect x="41" y="60" width="2" height="2" fill="var(--c-acc-2)" />
                  <rect x="43" y="62" width="2" height="2" fill="var(--c-acc-1)" />
                  <rect x="43" y="63" width="2" height="1" fill="var(--c-acc-2)" />
                </g>
              )}
              {accessory === 'party_hat' && (
                <g className={`sl-acc ${accessoryDropped ? 'sl-dropped-head' : ''}`}>
                  <rect x="39" y="43" width="2" height="1" fill="var(--c-acc-2)" />
                  <rect x="39" y="44" width="2" height="2" fill="var(--c-acc-1)" />
                  <rect x="38" y="46" width="4" height="2" fill="var(--c-acc-2)" />
                  <rect x="37" y="48" width="6" height="2" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'bandage_cap' && (
                <g className={`sl-acc ${accessoryDropped ? 'sl-dropped-head' : ''}`}>
                  <rect x="36" y="49" width="8" height="2" fill="var(--c-acc-2)" />
                  <rect x="37" y="48" width="6" height="1" fill="var(--c-acc-2)" />
                  <rect x="38" y="49" width="4" height="1" fill="var(--c-acc-1)" />
                  <rect x="39" y="48" width="2" height="3" fill="var(--c-acc-1)" />
                </g>
              )}
              {accessory === 'tiny_cape' && (
                <g className={`sl-acc ${accessoryDropped ? 'sl-dropped-cape' : ''}`}>
                  <rect x="38" y="60" width="4" height="1" fill="var(--c-acc-2)" />
                  <rect x="39" y="61" width="2" height="1" fill="var(--c-acc-2)" />
                </g>
              )}

              {/* Sleepy Zzz */}
              <g className="sl-zzz">
                <rect x="47" y="48" width="3" height="1" fill="var(--c-ghost-shade)" />
                <rect x="48" y="49" width="1" height="1" fill="var(--c-ghost-shade)" />
                <rect x="47" y="50" width="3" height="1" fill="var(--c-ghost-shade)" />
              </g>
            </g>
          </g>
        </svg>

        <div className="sl-flare-layer" aria-hidden="true">
          <div className="sl-flare-circle" />
        </div>
        <div className="sl-none-fade" aria-hidden="true" />

        {machineState === 'timeout' && (
          <div className="sl-resting" aria-live="polite">
            <p className="sl-resting-title">The demo is resting</p>
            <p className="sl-resting-copy">
              Things took a little longer than usual. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sl-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        )}
      </div>

      <div className="sl-caption-bar">
        <div className="sl-caption">{caption}</div>
        <div className="sl-hint">Press &amp; hold the lantern</div>
      </div>
    </div>
  );
}

export default SceneALantern;
