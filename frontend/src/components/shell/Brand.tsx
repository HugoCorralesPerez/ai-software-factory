import { Link } from "react-router";

/** The mark: a line that goes back over itself once, and arrives. */
export function Brand() {
  return (
    <Link to="/" className="flex items-center gap-3 rounded-lg" aria-label="AI Software Factory">
      <svg viewBox="0 0 32 26" width="38" height="31" fill="none" aria-hidden>
        <path
          d="M2 20h11a6 6 0 1 0-.01 0H25"
          stroke="var(--color-ok-mark)"
          strokeWidth="2.6"
          strokeLinecap="round"
        />
        <circle cx="27" cy="20" r="3.4" fill="var(--color-hot)" />
      </svg>
      <span className="text-[0.9375rem] leading-[1.15] font-[640] tracking-tight [font-stretch:118%]">
        AI Software
        <br />
        Factory
      </span>
    </Link>
  );
}
