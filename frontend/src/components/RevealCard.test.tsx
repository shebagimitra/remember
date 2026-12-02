import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RevealPayload } from "../api/types";
import { AUDIO_FAILED_MESSAGE } from "./AudioPlayer";
import { RevealCard } from "./RevealCard";

const VERBATIM = "FIXTURE:  Dear Sam,\n\nI'm so proud of you &amp; <b>everything</b> you do.  “Always.”  ";

function payload(overrides: Partial<RevealPayload> = {}): RevealPayload {
  return {
    kind: "reveal",
    tier: "strong",
    framing: null,
    sender_name: "FIXTURE: Grandma Rose",
    type: "note",
    text: VERBATIM,
    media_url: null,
    caption: null,
    ...overrides,
  };
}

const VOICE = payload({
  type: "voice",
  text: "FIXTURE: Hello love, it is Grandma. Call me when you can.",
  media_url: "/media/rose_voice.mp3",
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("RevealCard", () => {
  it("test_reveal_card_renders_verbatim: text is shown exactly as given", () => {
    render(<RevealCard reveal={payload()} />);
    const quote = screen.getByTestId("reveal-text");
    expect(quote.textContent).toBe(VERBATIM);
    expect(quote.querySelector("b")).toBeNull();
    expect(screen.getByRole("heading", { name: "FIXTURE: Grandma Rose" })).toBeInTheDocument();
  });

  it("shows near-match framing only for near reveals that carry it", () => {
    const { rerender } = render(
      <RevealCard reveal={payload({ tier: "near", framing: "FIXTURE: This is close to what you asked." })} />,
    );
    expect(screen.getByTestId("reveal-framing")).toHaveTextContent("FIXTURE: This is close to what you asked.");
    rerender(<RevealCard reveal={payload()} />);
    expect(screen.queryByTestId("reveal-framing")).toBeNull();
  });

  it("test_reveal_card_no_date: no written date and no date control", () => {
    render(<RevealCard reveal={payload()} />);
    expect(screen.queryByRole("button", { name: /written|when/i })).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    const text = screen.getByTestId("reveal-card").textContent ?? "";
    expect(text).not.toMatch(/\b(19|20)\d{2}\b/);
    expect(text).not.toMatch(/written/i);
    expect(screen.queryByRole("time")).toBeNull();
    expect(document.querySelector("time")).toBeNull();
  });

  it("never shows counts or pool sizes", () => {
    render(<RevealCard reveal={payload({ tier: "near", framing: "FIXTURE: A little different." })} />);
    const text = screen.getByTestId("reveal-card").textContent ?? "";
    expect(text).not.toMatch(/\b\d+\s+(notes?|more|others?|left|total)\b/i);
    expect(text).not.toMatch(/\bof \d+\b/i);
  });

  it("renders a photo with its caption", () => {
    render(
      <RevealCard
        reveal={payload({
          type: "photo",
          text: "",
          media_url: "/media/lake.jpg",
          caption: "FIXTURE: Our summer at the lake",
        })}
      />,
    );
    const image = screen.getByRole("img", { name: "FIXTURE: Our summer at the lake" });
    expect(image).toHaveAttribute("src", "/media/lake.jpg");
    expect(screen.getByText("FIXTURE: Our summer at the lake").tagName).toBe("FIGCAPTION");
  });

  it("test_audio_player_renders_and_toggles_transcript: transcript is off by default", async () => {
    const user = userEvent.setup();
    render(<RevealCard reveal={VOICE} />);
    expect(screen.getByTestId("audio-player")).toBeInTheDocument();
    expect(screen.getByTestId("audio-element")).toHaveAttribute("src", "/media/rose_voice.mp3");
    expect(screen.queryByText(VOICE.text)).toBeNull();
    expect(screen.queryByTestId("reveal-text")).toBeNull();

    const toggle = screen.getByRole("button", { name: "Show transcript" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(screen.getByText(VOICE.text)).toBeVisible();
    expect(screen.getByRole("button", { name: "Hide transcript" })).toHaveAttribute("aria-expanded", "true");
    await user.click(screen.getByRole("button", { name: "Hide transcript" }));
    expect(screen.queryByText(VOICE.text)).toBeNull();
  });

  it("transcript toggle works from the keyboard with Enter and Space", async () => {
    const user = userEvent.setup();
    render(<RevealCard reveal={VOICE} />);
    const toggle = screen.getByRole("button", { name: "Show transcript" });
    toggle.focus();
    await user.keyboard("{Enter}");
    expect(screen.getByText(VOICE.text)).toBeInTheDocument();
    await user.keyboard(" ");
    expect(screen.queryByText(VOICE.text)).toBeNull();
  });

  it("play and pause buttons drive the audio element from the keyboard", async () => {
    const user = userEvent.setup();
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    const pause = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => undefined);
    render(<RevealCard reveal={VOICE} />);
    const audio = screen.getByTestId("audio-element");

    await user.tab();
    const playButton = screen.getByRole("button", { name: "Play" });
    expect(playButton).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(play).toHaveBeenCalledTimes(1);

    fireEvent.play(audio);
    const pauseButton = screen.getByRole("button", { name: "Pause" });
    expect(pauseButton).toHaveAttribute("aria-pressed", "true");
    Object.defineProperty(audio, "paused", { value: false, configurable: true });
    await user.keyboard(" ");
    expect(pause).toHaveBeenCalledTimes(1);
  });

  it("seek slider is a focusable range with a readable value", () => {
    render(<RevealCard reveal={VOICE} />);
    const audio = screen.getByTestId("audio-element");
    const seek = screen.getByRole("slider", { name: "Seek" });
    expect(seek).toBeDisabled();
    Object.defineProperty(audio, "duration", { value: 90, configurable: true });
    fireEvent.loadedMetadata(audio);
    expect(seek).toBeEnabled();
    expect(seek).toHaveAttribute("aria-valuetext", "0:00 of 1:30");
    fireEvent.change(seek, { target: { value: "30" } });
    expect(audio).toHaveProperty("currentTime", 30);
  });

  it("fails loudly when the media path is not under /media/", () => {
    render(<RevealCard reveal={{ ...VOICE, media_url: "https://elsewhere.example/a.mp3" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent(AUDIO_FAILED_MESSAGE);
    expect(screen.queryByTestId("audio-element")).toBeNull();
  });

  it("fails loudly when the audio file cannot load", () => {
    render(<RevealCard reveal={VOICE} />);
    fireEvent.error(screen.getByTestId("audio-element"));
    expect(screen.getByRole("alert")).toHaveTextContent(AUDIO_FAILED_MESSAGE);
  });

  it("fails loudly when playback is rejected", async () => {
    const user = userEvent.setup();
    vi.spyOn(HTMLMediaElement.prototype, "play").mockRejectedValue(new Error("blocked"));
    render(<RevealCard reveal={VOICE} />);
    await user.click(screen.getByRole("button", { name: "Play" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(AUDIO_FAILED_MESSAGE);
  });
});
