import { RESTING_MESSAGE } from "../api/types";

interface Props {
  onRetry: () => void;
}

/** The one failure screen. It is never the `none` screen and carries no detail about the error. */
export function RestingNotice({ onRetry }: Props) {
  return (
    <div className="resting" role="alert" data-testid="resting">
      <p>{RESTING_MESSAGE}</p>
      <button type="button" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}
