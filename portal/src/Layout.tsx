import { useCallback, useEffect, useState } from "react";
import { Outlet, useParams } from "react-router";

import { type Me, type MyBusiness, rememberBusiness } from "./api";
import { PhoneParts, PhoneTop } from "./PhoneBars";
import { Sidebar } from "./Sidebar";
import { useIsPhone } from "./ui/useMedia";
import { Notify } from "./ui/useNotify";

// Long enough to read a short sentence twice.
const NOTICE_TIME = 5000;

interface Props {
  account: Me["account"];
  businesses: MyBusiness[];
}

export function Layout({ account, businesses }: Props) {
  const { businessId } = useParams();
  const isPhone = useIsPhone();
  const [notice, notify] = useNotice();
  const current = businesses.find((item) => String(item.id) === businessId);
  const isInvented = current
    ? current.is_synthetic
    : businesses.some((item) => item.is_synthetic);
  const frame = { account, businesses, current };

  useRememberedBusiness(current?.id);

  return (
    <Notify value={notify}>
      <div className="shell">
        <a className="skip" href="#content">
          Skip to the content
        </a>
        {isPhone ? <PhoneTop {...frame} /> : <Sidebar {...frame} />}
        <div className="content">
          {isInvented && (
            <aside className="invented" aria-label="About this data">
              <strong>Invented data.</strong> No real person or shop is shown
              here.
            </aside>
          )}
          <Outlet context={current} />
        </div>
        {isPhone && <PhoneParts current={current} />}
        <p className="toast" role="status">
          {notice}
        </p>
      </div>
    </Notify>
  );
}

function useNotice(): [string, (text: string) => void] {
  const [notice, setNotice] = useState({ text: "" });

  useEffect(() => {
    if (notice.text === "") {
      return;
    }

    const timer = setTimeout(() => {
      setNotice({ text: "" });
    }, NOTICE_TIME);

    return () => {
      clearTimeout(timer);
    };
  }, [notice]);

  const notify = useCallback((text: string) => {
    setNotice({ text });
    // The button that was used is often gone, so a keyboard goes on from here.
    document.getElementById("content")?.focus({ preventScroll: true });
  }, []);

  return [notice.text, notify];
}

/** So that the next sign-in, or the switch of workspaces, leads here. */
function useRememberedBusiness(id: number | undefined) {
  useEffect(() => {
    if (id === undefined) {
      return;
    }

    const known = id;

    function remember() {
      rememberBusiness(known).catch(() => {
        // Only the next start is another one. Nothing here depends on it.
      });
    }

    // "Back" can show the page again without loading it.
    function rememberAgain(event: PageTransitionEvent) {
      if (event.persisted) {
        remember();
      }
    }

    remember();
    window.addEventListener("pageshow", rememberAgain);

    return () => {
      window.removeEventListener("pageshow", rememberAgain);
    };
  }, [id]);
}
