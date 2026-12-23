import { useId } from "react";

interface Props {
  score: number;
  hot?: boolean;
  swing?: boolean;
  size?: "sm" | "lg";
}

/** The die-cut kraft swing tag that carries a deal's score. Turns into a price-gun sticker when hot. */
export function Tag({ score, hot = false, swing = false, size = "sm" }: Props) {
  const id = useId().replace(/:/g, "");
  const scale = size === "lg" ? 1.3 : 1;
  const w = 58 * scale;
  const h = 44 * scale;
  return (
    <svg
      className="tag"
      width={w}
      height={h}
      viewBox="-6 -12 58 44"
      role="img"
      aria-label={"Deal score " + score + (hot ? ", alert" : "")}
    >
      <defs>
        <mask id={"hole" + id}>
          <rect x="-6" y="-12" width="58" height="44" fill="#fff" />
          <circle cx="9" cy="16" r="2.6" fill="#000" />
        </mask>
      </defs>
      <g className={swing ? "tag-swing" : undefined} style={{ transformBox: "view-box", transformOrigin: "9px 16px" }}>
        <path d="M9 16 C 4 8, 0 0, -4 -10" fill="none" stroke="var(--muted)" strokeWidth="1" opacity="0.7" strokeLinecap="round" />
        <path
          d="M11 2 H48 a2 2 0 0 1 2 2 V28 a2 2 0 0 1 -2 2 H11 L3 22.5 V9.5 Z"
          fill={hot ? "var(--sticker)" : "var(--kraft)"}
          mask={"url(#hole" + id + ")"}
        />
        <text
          x="30.5"
          y="23.5"
          textAnchor="middle"
          fontSize="19"
          fill={hot ? "var(--sticker-ink)" : "var(--kraft-ink)"}
        >
          {score}
        </text>
      </g>
    </svg>
  );
}
