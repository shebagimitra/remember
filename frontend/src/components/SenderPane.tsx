import { useEffect, useState } from "react";
import type {
  ApiClient,
  DailyPromptCard,
  InterviewAction,
  InterviewStepResponse,
  Person,
  Relationship,
} from "../api/types";
import { RestingNotice } from "./RestingNotice";

interface Props {
  client: ApiClient;
  sender: Person;
  people: Person[];
  relationships: Relationship[];
}

export function SenderPane({ client, sender, people, relationships }: Props) {
  const recipients = people.filter((person) =>
    relationships.some((rel) => rel.sender_id === sender.id && rel.recipient_id === person.id),
  );
  const others = people.filter((person) => person.id !== sender.id);

  const [failed, setFailed] = useState(false);
  const [prompt, setPrompt] = useState<DailyPromptCard | null>(null);
  const [recipientId, setRecipientId] = useState(recipients[0]?.id ?? "");
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState(false);
  const [interviewee, setInterviewee] = useState<string | null>(null);
  const [step, setStep] = useState<InterviewStepResponse | null>(null);
  const [answer, setAnswer] = useState("");

  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    client
      .getDailyPrompt(sender.id)
      .then((card) => {
        if (!live) return;
        setPrompt(card);
        setFailed(false);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [client, sender.id, attempt]);

  async function save() {
    try {
      await client.createContribution({
        sender_id: sender.id,
        recipient_id: recipientId,
        type: "note",
        text: note,
        media_path: null,
        caption: null,
        event_id: null,
        unlock_at: null,
      });
      setNote("");
      setSaved(true);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }

  async function advance(personId: string, action: InterviewAction, answerText: string | null) {
    try {
      setStep(await client.nextInterviewStep({ person_id: personId, action, answer_text: answerText }));
      setAnswer("");
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }

  return (
    <section className="pane sender-pane" aria-label="Sender">
      <h2>{sender.name}</h2>
      {failed && <RestingNotice onRetry={() => setAttempt((value) => value + 1)} />}
      {prompt !== null && (
        <aside className="prompt-card" data-testid="daily-prompt">
          <p>{prompt.prompt_text}</p>
        </aside>
      )}

      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault();
          if (note.trim() !== "" && recipientId !== "") void save();
        }}
      >
        <label>
          Write to
          <select value={recipientId} onChange={(event) => setRecipientId(event.target.value)}>
            {recipients.map((person) => (
              <option key={person.id} value={person.id}>
                {person.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Your words
          <textarea
            value={note}
            rows={4}
            onChange={(event) => {
              setNote(event.target.value);
              setSaved(false);
            }}
          />
        </label>
        <button type="submit" disabled={note.trim() === "" || recipientId === ""}>
          Save note
        </button>
        {saved && <p role="status">Saved.</p>}
      </form>

      <div className="interview">
        {interviewee === null ? (
          <label>
            + Add person
            <select
              value=""
              onChange={(event) => {
                if (event.target.value === "") return;
                setInterviewee(event.target.value);
                void advance(event.target.value, "skip", null);
              }}
            >
              <option value="">Choose...</option>
              {others.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}
                </option>
              ))}
            </select>
          </label>
        ) : step === null ? null : step.done ? (
          <p role="status">Interview finished.</p>
        ) : (
          <div data-testid="interview-step">
            <p>{step.question}</p>
            <textarea
              aria-label="Your answer"
              value={answer}
              rows={3}
              onChange={(event) => setAnswer(event.target.value)}
            />
            <button
              type="button"
              disabled={answer.trim() === ""}
              onClick={() => void advance(interviewee, "answer", answer)}
            >
              Answer
            </button>
            <button type="button" onClick={() => void advance(interviewee, "skip", null)}>
              Skip
            </button>
            <button type="button" onClick={() => void advance(interviewee, "stop", null)}>
              Stop
            </button>
          </div>
        )}
      </div>
    </section>
  );
}

