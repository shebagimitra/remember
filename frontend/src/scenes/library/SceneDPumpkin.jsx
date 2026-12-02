import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import scenesManifest from '../sceneSpecs';
import './SceneDPumpkin.css';

const PUMPKIN_SPEC = scenesManifest.scenes.find((s) => s.id === 'pumpkin');
const FACE_COUNT = 5;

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
  if (direction.scene !== 'pumpkin') {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'scene',
        message: `Expected scene "pumpkin", received "${String(direction.scene)}".`
      }
    };
  }
  if (!PUMPKIN_SPEC.palettes.includes(direction.palette)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'palette',
        message: `Invalid palette "${String(direction.palette)}".`
      }
    };
  }
  if (!PUMPKIN_SPEC.speeds.includes(direction.speed)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'speed',
        message: `Invalid speed "${String(direction.speed)}".`
      }
    };
  }
  if (!PUMPKIN_SPEC.accessories.includes(direction.accessory)) {
    return {
      ok: false,
      error: {
        code: 'INVALID_REVEAL_DIRECTION',
        field: 'accessory',
        message: `Invalid accessory "${String(direction.accessory)}".`
      }
    };
  }
  if (!PUMPKIN_SPEC.ghost_moods.includes(direction.ghost_mood)) {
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
  if (!Number.isInteger(cid) || cid < 0 || cid >= PUMPKIN_SPEC.captions.length) {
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
 * Scene D: "The Pumpkin" â€” Buffer Scene Component (C16)
 */
export function SceneDPumpkin({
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
  const [faceIdx, setFaceIdx] = useState(0);
  const [pkBouncing, setPkBouncing] = useState(false);
  const [ghostSpinning, setGhostSpinning] = useState(false);
  const [candleLit, setCandleLit] = useState(true);
  const [smokeSeq, setSmokeSeq] = useState(0);
  const [relightSeq, setRelightSeq] = useState(0);
  const [frameTilted, setFrameTilted] = useState(false);
  const [isPatient, setIsPatient] = useState(false);

  const startedAtRef = useRef(Date.now());
  const stateRef = useRef(machineState);
  const outcomeRef = useRef(resolveOutcome);
  const timersRef = useRef({ resolve: null, pk: null, spin: null });

  stateRef.current = machineState;
  outcomeRef.current = resolveOutcome;

  const clearAllTimers = useCallback(() => {
    if (timersRef.current.resolve) clearTimeout(timersRef.current.resolve);
    if (timersRef.current.pk) clearTimeout(timersRef.current.pk);
    if (timersRef.current.spin) clearTimeout(timersRef.current.spin);
    timersRef.current = { resolve: null, pk: null, spin: null };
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

  const handlePumpkinTap = () => {
    if (machineState !== 'playing') return;
    setFaceIdx((idx) => (idx + 1) % FACE_COUNT);
    if (!prefersReducedMotion()) {
      setPkBouncing(false);
      requestAnimationFrame(() => setPkBouncing(true));
      if (timersRef.current.pk) clearTimeout(timersRef.current.pk);
      timersRef.current.pk = setTimeout(() => setPkBouncing(false), 340);
    }
    if (outcomeRef.current === 'found' && Date.now() - startedAtRef.current >= minPlayMs) {
      executeResolve('found');
    }
  };

  const handleGhostTap = () => {
    if (machineState !== 'playing') return;
    if (!prefersReducedMotion()) {
      setGhostSpinning(false);
      requestAnimationFrame(() => setGhostSpinning(true));
      if (timersRef.current.spin) clearTimeout(timersRef.current.spin);
      timersRef.current.spin = setTimeout(() => setGhostSpinning(false), 500);
    }
    if (outcomeRef.current === 'found' && Date.now() - startedAtRef.current >= minPlayMs) {
      executeResolve('found');
    }
  };

  const handleCandleTap = () => {
    if (machineState !== 'playing') return;
    setCandleLit((prev) => {
      const next = !prev;
      if (!prefersReducedMotion()) {
        if (!next) setSmokeSeq((s) => s + 1);
        else setRelightSeq((r) => r + 1);
      }
      return next;
    });
  };

  if (!validation.ok) {
    return (
      <div className={`sd-root ${className}`.trim()} role="region" aria-label="Scene D resting">
        <div className="sd-viewport">
          <div className="sd-resting" aria-live="polite">
            <p className="sd-resting-title">The demo is resting</p>
            <p className="sd-resting-copy">
              Something didn't line up cleanly. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sd-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const { palette, speed, accessory, ghost_mood: mood, caption_id: captionId } = validation.value;
  const caption = PUMPKIN_SPEC.captions[captionId];
  const controlsDisabled = machineState !== 'playing';
  const isNone = resolveVariant === 'none';

  return (
    <div
      className={`sd-root ${className}`.trim()}
      data-palette={palette}
      data-speed={speed}
      data-mood={mood}
      data-face={String(faceIdx)}
      data-candle={candleLit ? 'lit' : 'out'}
      data-frame={frameTilted ? 'tilted' : 'straight'}
      data-patient={String(isPatient)}
      data-resolve={resolveVariant}
    >
      <div className="sd-viewport">
        <div className="sd-room-light" aria-hidden="true" />
        <div className="sd-room-dim" aria-hidden="true" />

        <button
          type="button"
          className="sd-hitbox sd-hb-candle"
          disabled={controlsDisabled}
          aria-label="Tap the candle to blow it out or relight it"
          aria-pressed={!candleLit}
          onClick={handleCandleTap}
        />

        <button
          type="button"
          className="sd-hitbox sd-hb-pumpkin"
          disabled={controlsDisabled}
          aria-label="Tap the big pumpkin to cycle through five silly faces"
          onClick={handlePumpkinTap}
        />

        <button
          type="button"
          className="sd-hitbox sd-hb-ghost"
          disabled={controlsDisabled}
          aria-label="Tap the ghost mailman to make it spin and hop"
          onClick={handleGhostTap}
        />

        <button
          type="button"
          className="sd-hitbox sd-hb-frame"
          disabled={controlsDisabled}
          aria-label="Tap the framed picture on the wall to tilt it and peek behind it"
          aria-pressed={frameTilted}
          onClick={() => setFrameTilted((t) => !t)}
        />

        <svg
          className="sd-svg"
          viewBox="0 0 80 80"
          xmlns="http://www.w3.org/2000/svg"
          role="img"
          aria-label="A big pixel pumpkin on a dark wooden table beside a flickering candle and a tiny ghost mailman holding a sealed envelope"
        >
          {/* 1. Room & Table */}
          <g>
            <rect x="0" y="0" width="80" height="55" fill="var(--c-wall)" />
            <rect x="12" y="0" width="2" height="55" fill="var(--c-bg)" opacity="0.24" />
            <rect x="30" y="0" width="2" height="55" fill="var(--c-bg)" opacity="0.24" />
            <rect x="48" y="0" width="2" height="55" fill="var(--c-bg)" opacity="0.24" />
            <rect x="66" y="0" width="2" height="55" fill="var(--c-bg)" opacity="0.24" />

            {/* Wall Frame + Spider */}
            <rect x="59" y="11" width="2" height="2" fill="var(--c-metal)" />
            <g className="sd-spider">
              <rect x="65" y="18" width="1" height="8" fill="var(--c-ghost-shade)" opacity="0.55" />
              <rect x="64" y="26" width="3" height="2" fill="var(--c-bg)" />
              <rect x="63" y="26" width="1" height="1" fill="var(--c-bg)" />
              <rect x="67" y="26" width="1" height="1" fill="var(--c-bg)" />
              <rect x="64" y="27" width="1" height="1" fill="var(--c-flame)" />
              <rect x="66" y="27" width="1" height="1" fill="var(--c-flame)" />
            </g>
            <g className="sd-frame-group">
              <rect x="52" y="13" width="16" height="12" fill="var(--c-table)" />
              <rect x="54" y="15" width="12" height="8" fill="var(--c-bg)" opacity="0.78" />
              <rect x="57" y="17" width="6" height="4" fill="var(--c-env)" opacity="0.45" />
              <rect x="59" y="18" width="2" height="1" fill="var(--c-seal)" opacity="0.75" />
            </g>

            <g className="sd-candle-halo">
              <rect x="2" y="34" width="18" height="20" fill="var(--c-glow)" opacity="0.14" />
              <rect x="4" y="38" width="12" height="14" fill="var(--c-glow)" opacity="0.18" />
            </g>

            <rect x="0" y="55" width="80" height="14" fill="var(--c-table-top)" />
            <rect x="0" y="55" width="80" height="1" fill="var(--c-metal)" opacity="0.35" />
            <rect x="0" y="69" width="80" height="3" fill="var(--c-table)" />
            <rect x="0" y="72" width="80" height="8" fill="var(--c-bg)" />
            <rect x="10" y="60" width="14" height="1" fill="var(--c-table)" opacity="0.4" />
            <rect x="46" y="64" width="18" height="1" fill="var(--c-table)" opacity="0.4" />
          </g>

          {/* 2. Candle + Smoke */}
          <g>
            <rect x="6" y="61" width="7" height="2" fill="var(--c-bg)" opacity="0.45" />
            <rect x="6" y="59" width="7" height="2" fill="var(--c-metal)" />
            <rect x="12" y="57" width="2" height="3" fill="var(--c-metal)" />
            <rect x="7" y="50" width="5" height="9" fill="var(--c-env)" />
            <rect x="11" y="50" width="1" height="9" fill="var(--c-env-shade)" />
            <rect x="8" y="51" width="1" height="3" fill="var(--c-env-shade)" />
            <rect x="9" y="48" width="1" height="2" fill="var(--c-bg)" />

            {smokeSeq > 0 && !candleLit && (
              <g key={smokeSeq} className="sd-smoke sd-puffing">
                <rect x="9" y="45" width="1" height="2" fill="var(--c-ghost-shade)" opacity="0.75" />
                <rect x="10" y="43" width="1" height="2" fill="var(--c-ghost-shade)" opacity="0.6" />
                <rect x="9" y="41" width="1" height="2" fill="var(--c-ghost-shade)" opacity="0.4" />
              </g>
            )}

            <g key={relightSeq} className={`sd-candle-flame ${relightSeq > 0 && candleLit ? 'sd-relighting' : ''}`}>
              <g className="sd-candle-f0">
                <rect x="9" y="43" width="1" height="2" fill="var(--c-glow)" />
                <rect x="8" y="45" width="3" height="3" fill="var(--c-flame)" />
                <rect x="9" y="46" width="1" height="2" fill="var(--c-flame-core)" />
              </g>
              <g className="sd-candle-f1">
                <rect x="10" y="42" width="1" height="2" fill="var(--c-glow)" />
                <rect x="8" y="44" width="3" height="4" fill="var(--c-flame)" />
                <rect x="9" y="46" width="1" height="2" fill="var(--c-flame-core)" />
              </g>
            </g>
          </g>

          {/* 3. Big Pumpkin (5 faces + blink) */}
          <g>
            <rect x="17" y="62" width="24" height="3" fill="var(--c-bg)" opacity="0.5" />
            <g className={`sd-pk-rig ${pkBouncing ? 'sd-bouncing' : ''}`}>
              <rect x="28" y="30" width="3" height="2" fill="var(--c-stem)" />
              <rect x="30" y="29" width="2" height="1" fill="var(--c-stem)" />
              <rect x="27" y="32" width="4" height="3" fill="var(--c-stem)" />

              <rect x="20" y="35" width="18" height="2" fill="var(--c-pumpkin)" />
              <rect x="17" y="37" width="24" height="3" fill="var(--c-pumpkin)" />
              <rect x="15" y="40" width="28" height="17" fill="var(--c-pumpkin)" />
              <rect x="17" y="57" width="24" height="3" fill="var(--c-pumpkin)" />
              <rect x="20" y="60" width="18" height="2" fill="var(--c-pumpkin)" />

              <rect x="22" y="36" width="1" height="25" fill="var(--c-pumpkin-dark)" opacity="0.45" />
              <rect x="35" y="36" width="1" height="25" fill="var(--c-pumpkin-dark)" opacity="0.45" />
              <rect x="40" y="39" width="3" height="18" fill="var(--c-pumpkin-dark)" opacity="0.6" />
              <rect x="17" y="59" width="24" height="2" fill="var(--c-pumpkin-dark)" opacity="0.5" />
              <rect x="18" y="40" width="2" height="5" fill="var(--c-glow)" opacity="0.35" />

              {faceIdx === 0 && (
                <g>
                  <g className="sd-pk-eyes">
                    <rect x="22" y="45" width="3" height="3" fill="var(--c-flame)" />
                    <rect x="33" y="45" width="3" height="3" fill="var(--c-flame)" />
                    <rect x="23" y="46" width="1" height="1" fill="var(--c-flame-core)" />
                    <rect x="34" y="46" width="1" height="1" fill="var(--c-flame-core)" />
                  </g>
                  <rect x="23" y="52" width="2" height="1" fill="var(--c-flame)" />
                  <rect x="25" y="53" width="8" height="2" fill="var(--c-flame)" />
                  <rect x="33" y="52" width="2" height="1" fill="var(--c-flame)" />
                </g>
              )}
              {faceIdx === 1 && (
                <g>
                  <g className="sd-pk-eyes">
                    <rect x="22" y="44" width="4" height="3" fill="var(--c-flame)" />
                    <rect x="32" y="44" width="4" height="3" fill="var(--c-flame)" />
                    <rect x="23" y="44" width="2" height="1" fill="var(--c-pumpkin)" />
                    <rect x="33" y="44" width="2" height="1" fill="var(--c-pumpkin)" />
                  </g>
                  <rect x="21" y="51" width="16" height="4" fill="var(--c-flame)" />
                  <rect x="24" y="51" width="2" height="2" fill="var(--c-pumpkin)" />
                  <rect x="29" y="53" width="2" height="2" fill="var(--c-pumpkin)" />
                  <rect x="33" y="51" width="2" height="2" fill="var(--c-pumpkin)" />
                </g>
              )}
              {faceIdx === 2 && (
                <g>
                  <g className="sd-pk-eyes">
                    <rect x="22" y="45" width="3" height="3" fill="var(--c-flame)" />
                    <rect x="32" y="46" width="4" height="1" fill="var(--c-flame)" />
                    <rect x="35" y="45" width="1" height="1" fill="var(--c-flame)" />
                  </g>
                  <rect x="24" y="52" width="9" height="2" fill="var(--c-flame)" />
                  <rect x="33" y="51" width="2" height="2" fill="var(--c-flame)" />
                </g>
              )}
              {faceIdx === 3 && (
                <g>
                  <g className="sd-pk-eyes">
                    <rect x="22" y="43" width="4" height="4" fill="var(--c-flame)" />
                    <rect x="32" y="43" width="4" height="4" fill="var(--c-flame)" />
                    <rect x="23" y="44" width="2" height="2" fill="var(--c-flame-core)" />
                    <rect x="33" y="44" width="2" height="2" fill="var(--c-flame-core)" />
                  </g>
                  <rect x="27" y="50" width="4" height="5" fill="var(--c-flame)" />
                  <rect x="26" y="51" width="6" height="3" fill="var(--c-flame)" />
                </g>
              )}
              {faceIdx === 4 && (
                <g>
                  <g className="sd-pk-eyes">
                    <rect x="22" y="45" width="3" height="2" fill="var(--c-flame)" />
                    <rect x="33" y="45" width="3" height="2" fill="var(--c-flame)" />
                  </g>
                  <rect x="23" y="51" width="12" height="2" fill="var(--c-flame)" />
                  <rect x="30" y="53" width="4" height="3" fill="var(--c-blush)" />
                  <rect x="31" y="56" width="2" height="1" fill="var(--c-blush)" />
                  <rect x="32" y="53" width="1" height="2" fill="var(--c-seal)" opacity="0.6" />
                </g>
              )}
            </g>
          </g>

          {/* 4. Ghost Mailman + Sealed Envelope */}
          <g>
            <rect x="51" y="61" width="14" height="2" fill="var(--c-bg)" opacity="0.5" />
            <g className={`sd-ghost-spin ${ghostSpinning ? 'sd-spinning' : ''}`}>
              <g className="sd-ghost-rig">
                {accessory === 'tiny_cape' && (
                  <g>
                    <rect x="49" y="51" width="18" height="7" fill="var(--c-acc-1)" />
                    <rect x="48" y="55" width="20" height="3" fill="var(--c-acc-1)" />
                  </g>
                )}

                <rect x="55" y="45" width="6" height="1" fill="var(--c-ghost-shade)" />
                <rect x="55" y="46" width="8" height="1" fill="var(--c-ghost-shade)" />
                <rect x="53" y="47" width="10" height="1" fill="var(--c-ghost-shade)" />
                <rect x="53" y="48" width="11" height="1" fill="var(--c-ghost-shade)" />
                <rect x="52" y="49" width="12" height="6" fill="var(--c-ghost-shade)" />
                <rect x="51" y="55" width="14" height="2" fill="var(--c-ghost-shade)" />
                <rect x="51" y="57" width="2" height="1" fill="var(--c-ghost-shade)" />
                <rect x="54" y="57" width="8" height="1" fill="var(--c-ghost-shade)" />
                <rect x="63" y="57" width="2" height="1" fill="var(--c-ghost-shade)" />
                <rect x="55" y="58" width="2" height="1" fill="var(--c-ghost-shade)" />
                <rect x="59" y="58" width="2" height="1" fill="var(--c-ghost-shade)" />

                <rect x="55" y="46" width="5" height="1" fill="var(--c-ghost)" />
                <rect x="55" y="47" width="6" height="1" fill="var(--c-ghost)" />
                <rect x="54" y="48" width="7" height="2" fill="var(--c-ghost)" />
                <rect x="53" y="50" width="8" height="5" fill="var(--c-ghost)" />
                <rect x="53" y="55" width="7" height="1" fill="var(--c-ghost)" />
                <rect x="54" y="56" width="3" height="1" fill="var(--c-ghost)" />
                <rect x="58" y="56" width="2" height="1" fill="var(--c-ghost)" />

                {mood === 'cheeky' && (
                  <g>
                    <rect x="54" y="49" width="2" height="3" fill="var(--c-eye)" />
                    <rect x="58" y="51" width="2" height="1" fill="var(--c-eye)" />
                    <rect x="53" y="53" width="2" height="1" fill="var(--c-blush)" />
                    <rect x="56" y="54" width="3" height="1" fill="var(--c-eye)" />
                  </g>
                )}
                {mood === 'sleepy' && (
                  <g>
                    <rect x="54" y="51" width="2" height="1" fill="var(--c-eye)" />
                    <rect x="58" y="51" width="2" height="1" fill="var(--c-eye)" />
                    <rect x="53" y="53" width="2" height="1" fill="var(--c-blush)" />
                    <rect x="59" y="53" width="2" height="1" fill="var(--c-blush)" />
                    <rect x="56" y="54" width="2" height="1" fill="var(--c-eye)" />
                  </g>
                )}
                {mood === 'shy' && (
                  <g>
                    <rect x="54" y="50" width="2" height="2" fill="var(--c-eye)" />
                    <rect x="58" y="50" width="2" height="2" fill="var(--c-eye)" />
                    <rect x="53" y="53" width="2" height="1" fill="var(--c-blush)" />
                    <rect x="59" y="53" width="2" height="1" fill="var(--c-blush)" />
                  </g>
                )}
                {mood === 'cheerful' && (
                  <g>
                    <rect x="54" y="50" width="1" height="1" fill="var(--c-eye)" />
                    <rect x="55" y="49" width="1" height="1" fill="var(--c-eye)" />
                    <rect x="58" y="49" width="1" height="1" fill="var(--c-eye)" />
                    <rect x="59" y="50" width="1" height="1" fill="var(--c-eye)" />
                    <rect x="53" y="53" width="2" height="1" fill="var(--c-blush)" />
                    <rect x="59" y="53" width="2" height="1" fill="var(--c-blush)" />
                    <rect x="56" y="54" width="2" height="1" fill="var(--c-eye)" />
                  </g>
                )}

                {accessory === 'tiny_cape' && (
                  <g>
                    <rect x="56" y="55" width="4" height="1" fill="var(--c-acc-2)" />
                    <rect x="57" y="56" width="2" height="1" fill="var(--c-acc-2)" />
                  </g>
                )}
                {accessory === 'scarf' && (
                  <g>
                    <rect x="52" y="55" width="12" height="2" fill="var(--c-acc-1)" />
                    <rect x="54" y="55" width="2" height="2" fill="var(--c-acc-2)" />
                    <rect x="59" y="55" width="2" height="2" fill="var(--c-acc-2)" />
                    <rect x="61" y="57" width="2" height="2" fill="var(--c-acc-1)" />
                  </g>
                )}
                {accessory === 'party_hat' && (
                  <g>
                    <rect x="57" y="38" width="2" height="1" fill="var(--c-acc-2)" />
                    <rect x="57" y="39" width="2" height="2" fill="var(--c-acc-1)" />
                    <rect x="56" y="41" width="4" height="2" fill="var(--c-acc-2)" />
                    <rect x="55" y="43" width="6" height="2" fill="var(--c-acc-1)" />
                  </g>
                )}
                {accessory === 'bandage_cap' && (
                  <g>
                    <rect x="54" y="44" width="8" height="2" fill="var(--c-acc-2)" />
                    <rect x="55" y="43" width="6" height="1" fill="var(--c-acc-2)" />
                    <rect x="56" y="44" width="4" height="1" fill="var(--c-acc-1)" />
                    <rect x="57" y="43" width="2" height="3" fill="var(--c-acc-1)" />
                  </g>
                )}

                {!isNone ? (
                  <g>
                    <rect x="46" y="52" width="10" height="7" fill="var(--c-env)" />
                    <rect x="46" y="58" width="10" height="1" fill="var(--c-env-shade)" />
                    <rect x="47" y="53" width="1" height="1" fill="var(--c-env-shade)" />
                    <rect x="48" y="54" width="1" height="1" fill="var(--c-env-shade)" />
                    <rect x="53" y="54" width="1" height="1" fill="var(--c-env-shade)" />
                    <rect x="54" y="53" width="1" height="1" fill="var(--c-env-shade)" />
                    <rect className="sd-seal-glow" x="49" y="53" width="4" height="4" fill="var(--c-flame)" />
                    <rect x="50" y="54" width="2" height="2" fill="var(--c-seal)" />
                  </g>
                ) : (
                  <g>
                    <rect x="49" y="51" width="2" height="3" fill="var(--c-ghost-shade)" />
                    <rect x="64" y="50" width="3" height="3" fill="var(--c-ghost)" />
                    <rect x="65" y="48" width="1" height="2" fill="var(--c-ghost)" />
                  </g>
                )}
              </g>
            </g>
          </g>
        </svg>

        <div className="sd-open-layer" aria-hidden="true">
          <div className="sd-open-burst" />
        </div>
        <div className="sd-none-fade" aria-hidden="true" />

        {machineState === 'timeout' && (
          <div className="sd-resting" aria-live="polite">
            <p className="sd-resting-title">The demo is resting</p>
            <p className="sd-resting-copy">
              Things took a little longer than usual. Give it another try whenever you're ready.
            </p>
            {onRetry && (
              <button type="button" className="sd-retry-btn" onClick={onRetry}>
                Try again
              </button>
            )}
          </div>
        )}
      </div>

      <div className="sd-caption-bar">
        <div className="sd-caption">{caption}</div>
        <div className="sd-hint">Tap the pumpkin or ghost</div>
      </div>
    </div>
  );
}

export default SceneDPumpkin;
