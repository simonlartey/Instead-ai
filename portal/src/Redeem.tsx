import { type SubmitEvent, useEffect, useRef, useState } from "react";
import { useParams } from "react-router";

import { ApiError, type RedeemedOffer, redeemCode } from "./api";
import { SaveProblem } from "./SaveProblem";
import { useSave } from "./useSave";
import { describeExactPrice } from "./words";

export function Redeem() {
  const { businessId = "" } = useParams();

  // The key makes sure that nothing stays from another business.
  return <RedeemAt key={businessId} businessId={businessId} />;
}

function RedeemAt({ businessId }: { businessId: string }) {
  const [save, isSaving, error] = useSave();
  const [code, setCode] = useState("");
  const [offer, setOffer] = useState<RedeemedOffer | null>(null);
  // The same for each try of one code, so a lost answer costs nothing.
  const requestId = useRef(crypto.randomUUID());
  const input = useRef<HTMLInputElement>(null);
  const result = useRef<HTMLElement>(null);

  // Read out what to hand over, or go back to the code that was wrong.
  useEffect(() => {
    if (offer !== null) {
      result.current?.focus();
    }
  }, [offer]);
  useEffect(() => {
    if (error !== null) {
      input.current?.focus();
    }
  }, [error]);

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setOffer(null);

    let taken: RedeemedOffer;
    save(
      async () => {
        taken = await redeemCode(businessId, code, requestId.current);
      },
      () => {
        setOffer(taken);
        setCode("");
        requestId.current = crypto.randomUUID();
      },
    );
  }

  const isWrong =
    error instanceof ApiError &&
    [400, 404, 409].includes(error.status) &&
    error.reason !== undefined;

  return (
    <>
      <title>Take a code | Instead for business</title>
      <h1>Take a code</h1>
      <p>
        Ask for the code of the person. It works once, so press the button when
        you hand out the offer.
      </p>
      <form className="edit card redeem" onSubmit={submit}>
        <label>
          Code
          <input
            ref={input}
            value={code}
            onChange={(event) => {
              setCode(event.target.value);
              // Another code is another request.
              requestId.current = crypto.randomUUID();
            }}
            required
            maxLength={20}
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            placeholder="K7QF-29MX"
            aria-invalid={isWrong}
            aria-describedby={isWrong ? "code-problem" : undefined}
          />
        </label>
        {isWrong ? (
          <p className="old" role="alert" id="code-problem">
            <strong>Don’t hand it out.</strong> {error.reason}
          </p>
        ) : (
          <SaveProblem error={error} reload={() => undefined} />
        )}
        <div className="actions">
          <button type="submit" className="main" disabled={isSaving}>
            {isSaving ? "Checking…" : "Take this code"}
          </button>
        </div>
      </form>
      {offer !== null && (
        <section
          className="card redeemed"
          aria-label="Hand this out"
          tabIndex={-1}
          ref={result}
        >
          <p className="saved">
            <strong>The code is good. Hand this out:</strong>
          </p>
          <h2>{offer.title}</h2>
          <p>{offer.details}</p>
          <p>
            <strong>Price:</strong> {describeExactPrice(offer.price_cents)}
          </p>
        </section>
      )}
    </>
  );
}
