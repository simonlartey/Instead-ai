import { ApiError } from "./api";

interface Props {
  error: unknown;
  retry: () => void;
}

/** Say what went wrong and what to do about it. */
export function Problem({ error, retry }: Props) {
  const status = error instanceof ApiError ? error.status : 0;

  if (status === 401) {
    return (
      <div className="message" role="alert">
        <h1>You are signed out</h1>
        <p>
          <a href="/login">Sign in</a> to go on.
        </p>
      </div>
    );
  }

  if (status === 404) {
    return (
      <div className="message" role="alert">
        <h1>You can’t open this page</h1>
        <p>
          It does not exist, or your role in the business doesn’t include it.
          An owner can tell you who has access.
        </p>
      </div>
    );
  }

  return (
    <div className="message" role="alert">
      <h1>This page did not load</h1>
      <p>Check your connection, or wait a minute, and try again.</p>
      <button type="button" onClick={retry}>
        Load it again
      </button>
    </div>
  );
}
