import { useState } from "react";
import { NavLink, useLocation } from "react-router";

import { BusinessLinks } from "./BusinessMenu";
import { Icon } from "./Icon";
import { listParts } from "./parts";
import { Account, Brand, type FrameProps, PartLinks, Workspaces } from "./Sidebar";
import { Modal } from "./ui/Modal";

/** The top of a phone: where somebody is, and the way to another place. */
export function PhoneTop({ account, businesses, current }: FrameProps) {
  // The page on which it was opened. Another one closes it.
  const [openOn, setOpenOn] = useState<string>();
  const { key } = useLocation();

  function close() {
    setOpenOn(undefined);
  }

  return (
    <div className="phone-top">
      <Brand />
      <button
        type="button"
        aria-haspopup="dialog"
        onClick={() => {
          setOpenOn(key);
        }}
      >
        <span>{current?.name ?? "Choose a business"}</span>
        <Icon name="down" />
      </button>
      {openOn === key && (
        <Modal title="Switch workspace" close={close} isSheet>
          <Workspaces />
          <BusinessLinks businesses={businesses} current={current} />
          <Account account={account} />
        </Modal>
      )}
    </div>
  );
}

/** The parts for each day at the bottom, and all others one step away. */
export function PhoneParts({ current }: Pick<FrameProps, "current">) {
  const [isOpen, setIsOpen] = useState(false);
  const { pathname } = useLocation();
  const parts = listParts(current);
  const settings = parts.filter(({ isSetting }) => isSetting);

  // Nothing to choose, as for the staff.
  if (current === undefined || parts.length < 2) {
    return null;
  }

  function close() {
    setIsOpen(false);
  }

  const isInSettings = settings.some(({ path }) =>
    pathname.startsWith(`/${current.id}/${path}`),
  );

  return (
    <nav className="phone-parts" aria-label="Business">
      {parts
        .filter(({ isSetting }) => !isSetting)
        .map(({ path, name, icon }) => (
          <NavLink key={path} to={`/${current.id}/${path}`}>
            <Icon name={icon} />
            <span>{name}</span>
          </NavLink>
        ))}
      {settings.length > 0 && (
        <button
          type="button"
          aria-haspopup="dialog"
          aria-current={isInSettings ? "true" : undefined}
          onClick={() => {
            setIsOpen(true);
          }}
        >
          <Icon name="list" />
          <span>More</span>
        </button>
      )}
      {isOpen && (
        <Modal title="More" close={close} isSheet>
          <PartLinks
            label="Settings"
            business={current}
            parts={settings}
            onChoice={close}
          />
        </Modal>
      )}
    </nav>
  );
}
