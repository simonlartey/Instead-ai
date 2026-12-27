import { Link } from "react-router";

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
        <h2>You are signed out</h2>
        <p>
          <a className="link" href="/login">
            Sign in
          </a>{" "}
          to go on.
        </p>
      </div>
    );
  }

  if (status === 404) {
    return (
      <div className="message" role="alert">
        <h2>You can’t open this page</h2>
        <p>
          It does not exist, or your role in the business doesn’t include it.
          An owner can tell you who has access.
        </p>
      </div>
    );
  }

  if (status === 400) {
    return (
      <div className="message" role="alert">
        <h2>This filter doesn’t exist</h2>
        <p>
          The address of the page has a category or time that is not known.{" "}
          <Link className="link" to="?">
            Show all needs
          </Link>
        </p>
      </div>
    );
  }

  return (
    <div className="message" role="alert">
      <h2>
        {status === 409 ? "The list has changed" : "This page did not load"}
      </h2>
      <p>
        {status === 409
          ? "It was made again while you were reading."
          : "Check your connection, or wait a minute, and try again."}
      </p>
      <button type="button" className="button primary" onClick={retry}>
        Load it again
      </button>
    </div>
  );
}
