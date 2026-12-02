import { useId, useRef, useState, type ChangeEvent } from "react";
import "./RevealCard.css";

interface Props {
  src: string;
  label: string;
  transcript: string;
}

const MEDIA_PREFIX = "/media/";
export const AUDIO_FAILED_MESSAGE = "This recording could not be played.";

function formatTime(seconds: number): string {
  const whole = Number.isFinite(seconds) ? Math.max(0, Math.floor(seconds)) : 0;
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** Pixel-style player for a voice note. Native buttons and a range input keep it keyboard operable. */
export function AudioPlayer({ src, label, transcript }: Props) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const transcriptId = useId();
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  const [showTranscript, setShowTranscript] = useState(false);

  if (!src.startsWith(MEDIA_PREFIX) || failed) {
    return (
      <p className="audio-error" role="alert" data-testid="audio-error">
        {AUDIO_FAILED_MESSAGE}
      </p>
    );
  }

  const toggle = () => {
    const audio = audioRef.current;
    if (audio === null) return;
    if (audio.paused) {
      audio.play().catch(() => setFailed(true));
    } else {
      audio.pause();
    }
  };

  const seek = (event: ChangeEvent<HTMLInputElement>) => {
    const audio = audioRef.current;
    const next = Number(event.target.value);
    if (audio !== null) audio.currentTime = next;
    setPosition(next);
  };

  return (
    <div className="audio-player" role="group" aria-label={label} data-testid="audio-player">
      <audio
        ref={audioRef}
        src={src}
        preload="metadata"
        data-testid="audio-element"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
        onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
        onError={() => setFailed(true)}
      />
      <div className="audio-controls">
        <button type="button" className="pixel-button" onClick={toggle} aria-pressed={playing}>
          {playing ? "Pause" : "Play"}
        </button>
        <input
          type="range"
          className="audio-seek"
          aria-label="Seek"
          min={0}
          max={Number.isFinite(duration) && duration > 0 ? duration : 0}
          step={1}
          value={Math.min(position, duration > 0 ? duration : 0)}
          aria-valuetext={`${formatTime(position)} of ${formatTime(duration)}`}
          disabled={duration <= 0}
          onChange={seek}
        />
        <span className="audio-time" aria-hidden="true">
          {formatTime(position)} / {formatTime(duration)}
        </span>
      </div>
      <button
        type="button"
        className="pixel-button transcript-toggle"
        aria-expanded={showTranscript}
        aria-controls={transcriptId}
        onClick={() => setShowTranscript((open) => !open)}
      >
        {showTranscript ? "Hide transcript" : "Show transcript"}
      </button>
      <div id={transcriptId} className="transcript" hidden={!showTranscript}>
        {showTranscript && <p>{transcript}</p>}
      </div>
    </div>
  );
}
