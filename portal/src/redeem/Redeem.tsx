import { type SubmitEvent, useEffect, useRef, useState } from "react";
import { useParams } from "react-router";

import { ApiError, type RedeemedOffer, redeemCode } from "../api";
import { Verdict } from "../charts/marks";
import { SaveProblem } from "../SaveProblem";
import { Page } from "../ui/Page";
import { useSave } from "../useSave";
import { describeExactPrice } from "../words";
import { CodeInput } from "./CodeInput";

interface Taken {
  offer: RedeemedOffer;
  code: string;
  time: Date;
}

/** Take the code of a customer at the counter. */
export function Redeem() {
  const { businessId = "" } = useParams();

  // The key makes sure that nothing stays from another business.
  return <RedeemAt key={businessId} businessId={businessId} />;
}

function RedeemAt({ businessId }: { businessId: string }) {
  const [save, isSaving, error] = useSave();
  const [code, setCode] = useState("");
  const [taken, setTaken] = useState<Taken[]>([]);
  // What to hand out now. The next code replaces it.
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

    let given: RedeemedOffer;
    save(
      async () => {
        given = await redeemCode(businessId, code, requestId.current);
      },
      () => {
        setOffer(given);
        setTaken((old) => [{ offer: given, code, time: new Date() }, ...old]);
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
    <Page
      title="Redeem"
      details={{
        title: "Taken here",
        children: <TakenCodes taken={taken} />,
      }}
    >
      <form className="ticket" onSubmit={submit}>
        <h2>Enter the customer’s code</h2>
        <p className="muted">Take it when you hand over the offer.</p>
        <label className="sr-only" htmlFor="code">
          Code
        </label>
        <CodeInput
          id="code"
          ref={input}
          value={code}
          onChange={(typed) => {
            setCode(typed);
            // Another code is another request.
            requestId.current = crypto.randomUUID();
          }}
          aria-invalid={isWrong}
          aria-describedby={isWrong ? "code-problem" : undefined}
        />
        {isWrong ? (
          <p className="wrong" role="alert" id="code-problem">
            <strong>Don’t hand it out.</strong> {error.reason}
          </p>
        ) : (
          <SaveProblem error={error} reload={() => undefined} />
        )}
        <button
          type="submit"
          className="button primary wide"
          disabled={isSaving}
        >
          {isSaving ? "Checking…" : "Take this code"}
        </button>
      </form>
      {offer !== null && (
        <section
          className="hand-out"
          aria-label="Hand this out"
          tabIndex={-1}
          ref={result}
        >
          <Verdict fit="yes">Code taken</Verdict>
          <p className="muted">Hand this out:</p>
          <h2 className="lead">{offer.title}</h2>
          <p className="soft">{offer.details}</p>
          <p className="pays">
            <span className="muted">They pay</span>
            <b>{describeExactPrice(offer.price_cents)}</b>
          </p>
        </section>
      )}
    </Page>
  );
}

function TakenCodes({ taken }: { taken: Taken[] }) {
  return (
    <>
      <section className="section">
        {taken.length === 0 ? (
          <p className="muted">
            Codes that you take on this device appear here until you leave the
            page.
          </p>
        ) : (
          <ul className="facts">
            {taken.map(({ offer, code, time }) => (
              <li key={time.getTime()} className="between">
                <span>
                  <strong>{offer.title}</strong>
                  <span className="muted">
                    Code ending in {code.slice(-4)},{" "}
                    {time.toLocaleTimeString("en-US", { timeStyle: "short" })}
                  </span>
                </span>
                <b>{describeExactPrice(offer.price_cents)}</b>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="section">
        <h2>Good to know</h2>
        <ul className="notes">
          <li>
            Each code works once, also when two people type it at the same
            time.
          </li>
          <li>
            A place is kept for 48 hours, but not longer than the offer was
            to run. Codes still work if you end it early.
          </li>
          <li>If a code is not accepted, don’t hand over the offer.</li>
        </ul>
      </section>
    </>
  );
}
