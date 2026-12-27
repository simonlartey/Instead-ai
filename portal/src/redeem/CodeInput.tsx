import { type ComponentProps, useState } from "react";

const HALF = 4;
const LENGTH = 2 * HALF;

/** Letters and digits in two halves, however they were typed. */
export function formatCode(typed: string): string {
  const code = typed.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, LENGTH);

  return code.length > HALF
    ? `${code.slice(0, HALF)}-${code.slice(HALF)}`
    : code;
}

interface Props
  extends Omit<ComponentProps<"input">, "value" | "onChange" | "onSelect"> {
  value: string;
  onChange: (code: string) => void;
}

/**
 * One input over a cell for each letter.
 *
 * A screen reader, a keyboard and the clipboard only meet the input.
 */
export function CodeInput({ value, onChange, ...rest }: Props) {
  const [isAllSelected, setIsAllSelected] = useState(false);
  const code = value.replace("-", "");
  const cells = Array.from({ length: LENGTH }, (_, index) => (
    <i
      key={index}
      className={
        isAllSelected || index === Math.min(code.length, LENGTH - 1)
          ? "is-next"
          : undefined
      }
    >
      {code[index]}
    </i>
  ));

  return (
    <div className="code-input">
      <input
        {...rest}
        value={value}
        required
        pattern="[A-Z0-9]{4}-[A-Z0-9]{4}"
        title="A code has 8 letters and digits."
        autoComplete="off"
        autoCapitalize="characters"
        spellCheck={false}
        onChange={(event) => {
          onChange(formatCode(event.target.value));
        }}
        onSelect={({ currentTarget: input }) => {
          const { selectionStart: start, selectionEnd: end } = input;

          setIsAllSelected(start !== end);
          // Nobody can see where the cursor is, so it stays at the end.
          if (start === end && end !== input.value.length) {
            input.setSelectionRange(input.value.length, input.value.length);
          }
        }}
      />
      <div aria-hidden="true">
        {cells.slice(0, HALF)}
        <b />
        {cells.slice(HALF)}
      </div>
    </div>
  );
}
