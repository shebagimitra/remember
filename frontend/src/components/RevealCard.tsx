import type { RevealPayload } from "../api/types";
import { AudioPlayer } from "./AudioPlayer";
import "./RevealCard.css";

interface Props {
  reveal: RevealPayload;
}

/**
 * Renders a resolved reveal. All words come from the payload and are shown as-is.
 * The payload carries no written date, so none is shown. Nothing here exposes counts.
 */
export function RevealCard({ reveal }: Props) {
  const { sender_name: sender, type, text, media_url: mediaUrl, caption, framing } = reveal;
  const isVoice = type === "voice";
  const isPhoto = type === "photo";

  return (
    <article className="reveal-card" data-testid="reveal-card" aria-label={`A note from ${sender}`}>
      <h3 className="reveal-sender">{sender}</h3>
      {framing !== null && (
        <p className="reveal-framing" data-testid="reveal-framing">
          {framing}
        </p>
      )}
      {isPhoto && mediaUrl !== null && (
        <figure className="reveal-photo">
          <img src={mediaUrl} alt={caption ?? `A photo from ${sender}`} />
          {caption !== null && <figcaption>{caption}</figcaption>}
        </figure>
      )}
      {isVoice && mediaUrl !== null && (
        <AudioPlayer src={mediaUrl} label={`Voice note from ${sender}`} transcript={text} />
      )}
      {!isVoice && text !== "" && (
        <blockquote className="reveal-text" data-testid="reveal-text">
          {text}
        </blockquote>
      )}
      {!isPhoto && caption !== null && <p className="reveal-caption">{caption}</p>}
    </article>
  );
}
