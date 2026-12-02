interface Props {
  /** The count-safe message from the NonePayload, shown unchanged. */
  message: string;
  onDone: () => void;
}

/** The valid `none` screen: gentle, no counts, with the way back to the check-in. */
export function NoneScreen({ message, onDone }: Props) {
  return (
    <div className="none-screen scene-none" data-testid="none-screen">
      <p>{message}</p>
      <button type="button" onClick={onDone}>
        Back to check-in
      </button>
    </div>
  );
}
