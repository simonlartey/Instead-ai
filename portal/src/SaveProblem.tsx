import { ApiError } from "./api";

interface Props {
  error: unknown;
  reload: () => void;
}

/** Say why a change was not saved. What was typed stays in the form. */
export function SaveProblem({ error, reload }: Props) {
  if (error === null) {
    return null;
  }

  const { status, reason } =
    error instanceof ApiError ? error : { status: 0, reason: undefined };

  return (
    <div className="notice" role="alert">
      <p>
        <strong>This was not saved.</strong>{" "}
        {status === 401 ? (
          <a href="/login">Sign in again first.</a>
        ) : status === 404 ? (
          "It is gone, or you may no longer change it."
        ) : (status === 400 || status === 409) && reason !== undefined ? (
          reason
        ) : (
          "Check your connection, or wait a minute, and try again."
        )}
      </p>
      {(status === 404 || status === 409) && (
        <button type="button" className="button small" onClick={reload}>
          Load it again
        </button>
      )}
    </div>
  );
}
