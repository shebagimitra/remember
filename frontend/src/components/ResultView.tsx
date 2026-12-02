import type { CheckinResult } from "../api/types";
import { RestingNotice } from "./RestingNotice";
import { RevealCard } from "./RevealCard";

interface Props {
  result: CheckinResult;
  onRetry: () => void;
  onDone: () => void;
}

/** Result display after SceneHost hands off. Reveals render through RevealCard. */
export function ResultView({ result, onRetry, onDone }: Props) {
  switch (result.kind) {
    case "error":
      return <RestingNotice onRetry={onRetry} />;
    case "none":
      return (
        <div className="none-screen" data-testid="none-screen">
          <p>{result.message}</p>
          <button type="button" onClick={onDone}>
            Back to check-in
          </button>
        </div>
      );
    case "crisis":
      return (
        <div className="crisis" role="status" data-testid="crisis">
          <p>{result.message}</p>
          <button type="button" onClick={onDone}>
            Back to check-in
          </button>
        </div>
      );
    case "reveal":
      return (
        <div className="reveal" data-testid="reveal">
          <RevealCard reveal={result} />
          <button type="button" onClick={onDone}>
            Back to check-in
          </button>
        </div>
      );
  }
}
