import { type ReactNode, useId, useLayoutEffect, useRef } from "react";

interface Props {
  title: string;
  close: () => void;
  /** Comes from the bottom edge of a phone. */
  isSheet?: boolean;
  children: ReactNode;
}

/** A question or a menu above the page, for as long as it is rendered. */
export function Modal({ title, close, isSheet = false, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();

  // The browser keeps the focus inside, and gives it back afterwards.
  useLayoutEffect(() => {
    const opened = dialog.current;
    opened?.showModal();

    return () => {
      opened?.close();
    };
  }, []);

  return (
    <dialog
      ref={dialog}
      className={isSheet ? "modal sheet" : "modal"}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      onClick={(event) => {
        // Only the area around it counts as the dialog itself.
        if (event.target === event.currentTarget) {
          close();
        }
      }}
    >
      <div>
        <h2 id={id}>{title}</h2>
        {children}
      </div>
    </dialog>
  );
}
