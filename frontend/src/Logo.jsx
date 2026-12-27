import "./logo.css";

// Change this line to change the words under the name
const TAGLINE = "Money, made clear";

function Logo({ tagline = true }) {
  return (
    <span className="logo">
      <svg className="logo-mark" viewBox="0 0 40 40" aria-hidden="true">
        <rect width="40" height="40" rx="10" fill="#1b1f27" stroke="#2f3540" strokeWidth="0.6" />
        <circle cx="20" cy="20" r="14.5" fill="none" stroke="#c9a45c" strokeWidth="1.8" />
        <g fill="none" stroke="#c9a45c" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M14 13 H26.5" />
          <path d="M14 17.5 H26.5" />
          <path d="M14 13 H19 C24 13 24 22 19 22 H14" />
          <path d="M14.5 22 L24.5 30" />
        </g>
      </svg>
      <span className="logo-text">
        <span className="logo-name">
          Fin<span className="logo-accent">Guru</span>
        </span>
        {tagline && <span className="logo-tag">{TAGLINE}</span>}
      </span>
    </span>
  );
}

export default Logo;