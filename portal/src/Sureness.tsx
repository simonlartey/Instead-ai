import type { Level } from "./api";
import { SURENESS } from "./words";

const CORNERS = ["M12 1 23 12h-5l-6-6Z", "M23 12 12 23v-5l6-6Z"];
const LAST_CORNERS = ["M12 23 1 12h5l6 6Z", "M1 12 12 1v5l-6 6Z"];
const FILLED: Record<Level, number> = { low: 1, medium: 2, high: 4 };

/** The diamond of the logo, with more corners the surer we are. */
export function Sureness({ level }: { level: Level }) {
  return (
    <span className="sureness">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        {[...CORNERS, ...LAST_CORNERS].map((path, index) => (
          <path
            key={path}
            d={path}
            className={index < FILLED[level] ? "filled" : "open"}
          />
        ))}
      </svg>
      {SURENESS[level]}
    </span>
  );
}
