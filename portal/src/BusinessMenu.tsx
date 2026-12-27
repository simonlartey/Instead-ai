import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router";

import type { MyBusiness } from "./api";
import { Icon } from "./Icon";
import { findSame, ROLES } from "./parts";

interface Props {
  businesses: MyBusiness[];
  current: MyBusiness | undefined;
}

/** The name of the business, which opens the list of all others. */
export function BusinessMenu({ businesses, current }: Props) {
  // The page on which it was opened. Another one closes it.
  const [openOn, setOpenOn] = useState<string>();
  const { key } = useLocation();
  const isOpen = openOn === key;
  const menu = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!isOpen) {
      return;
    }

    function closeOutside(event: Event) {
      if (!menu.current?.contains(event.target as Node)) {
        setOpenOn(undefined);
      }
    }

    function closeWithKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpenOn(undefined);
        button.current?.focus();
      }
    }

    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("focusin", closeOutside);
    document.addEventListener("keydown", closeWithKey);

    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("focusin", closeOutside);
      document.removeEventListener("keydown", closeWithKey);
    };
  }, [isOpen]);

  return (
    <div className="business-menu" ref={menu}>
      <button
        type="button"
        ref={button}
        aria-expanded={isOpen}
        title={current?.name ?? "Choose a business"}
        onClick={() => {
          setOpenOn(isOpen ? undefined : key);
        }}
      >
        <span className="business-name">
          <strong>{current?.name ?? "Choose a business"}</strong>
          {current && <span>{ROLES[current.role]}</span>}
        </span>
        <Icon name="down" />
      </button>
      {isOpen && <BusinessLinks businesses={businesses} current={current} />}
    </div>
  );
}

/** Each business of this person, and the way to add one. */
export function BusinessLinks({ businesses, current }: Props) {
  const { pathname } = useLocation();

  return (
    <ul className="businesses">
      {businesses.map((item) => (
        <li key={item.id}>
          <Link
            to={findSame(item, pathname)}
            className="business-name"
            aria-current={item === current ? "true" : undefined}
          >
            <strong>{item.name}</strong>
            <span>{ROLES[item.role]}</span>
          </Link>
        </li>
      ))}
      <li className="add">
        <a href="/register-business">Add a business</a>
      </li>
    </ul>
  );
}
