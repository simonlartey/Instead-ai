import { type ReactNode, useId } from "react";

/** What connects a control with the words around it. */
interface ControlProps {
  id: string;
  "aria-describedby": string | undefined;
  "aria-invalid": boolean;
}

interface Props {
  label: string;
  hint?: ReactNode;
  /** Replaces the hint. */
  problem?: string | undefined;
  /** Written in front of what is typed, such as a dollar sign. */
  prefix?: string;
  children: (props: ControlProps) => ReactNode;
}

/** A control of a form with its name, and help below it. */
export function Field({ label, hint, problem, prefix, children }: Props) {
  const id = useId();
  const help = problem ?? hint;
  const control = children({
    id,
    "aria-describedby": help === undefined ? undefined : `${id}help`,
    "aria-invalid": problem !== undefined,
  });

  return (
    <div className="form-field">
      <label htmlFor={id}>{label}</label>
      {prefix === undefined ? (
        control
      ) : (
        <span className="has-prefix">
          <span aria-hidden="true">{prefix}</span>
          {control}
        </span>
      )}
      {help !== undefined && (
        <p className={problem === undefined ? "muted" : "wrong"} id={`${id}help`}>
          {help}
        </p>
      )}
    </div>
  );
}
