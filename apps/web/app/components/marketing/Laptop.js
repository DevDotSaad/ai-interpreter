'use client';

import { useEffect, useRef } from 'react';
import { reduced } from './Chrome';

/**
 * A laptop outline with dots orbiting inside it, none of which cross the screen.
 *
 * SVG and GSAP, no canvas and no WebGL: it is a few dozen dots and an outline,
 * and a second GPU context near the bottom of a long page costs more than it
 * shows.
 *
 * The containment is enforced by the geometry, not drawn to look that way: every
 * dot is placed on an ellipse strictly inside the screen rect, so no seed or
 * timing can put one outside the boundary and quietly contradict the caption
 * next to it.
 */
const W = 520, H = 340;
const SCREEN = { x: 60, y: 28, w: 400, h: 250, r: 10 };

const DOTS = Array.from({ length: 42 }, (_, i) => {
  // Deterministic: a hydration mismatch between server and client markup is not
  // worth a random number here.
  const g = (n, m) => ((Math.sin(i * n) + 1) / 2) * m;
  return {
    k: 0.20 + g(12.9898, 0.58),          // radius as a fraction of the half-axis
    a0: g(78.233, Math.PI * 2),          // starting angle
    dur: 14 + g(43.7585, 16),            // seconds per revolution
    r: 1.4 + g(7.13, 1.5),
    dir: i % 2 ? 1 : -1,
  };
});

export default function Laptop() {
  const ref = useRef(null);

  useEffect(() => {
    const svg = ref.current;
    if (!svg || reduced()) return;
    let killed = false, ctx;

    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      ctx = gsap.context(() => {
        svg.querySelectorAll('[data-orbit]').forEach((g, i) => {
          const d = DOTS[i];
          gsap.to(g, {
            rotation: 360 * d.dir, duration: d.dur, repeat: -1, ease: 'none',
            svgOrigin: `${SCREEN.x + SCREEN.w / 2} ${SCREEN.y + SCREEN.h / 2}`,
          });
          gsap.to(g.querySelector('circle'), {
            opacity: 0.25, duration: 1.6 + (i % 5) * 0.4, repeat: -1, yoyo: true,
            ease: 'sine.inOut',
          });
        });
      }, svg);
    })();

    return () => { killed = true; ctx?.revert(); };
  }, []);

  const cx = SCREEN.x + SCREEN.w / 2;
  const cy = SCREEN.y + SCREEN.h / 2;
  // 0.86 of the half-axis: strictly inside, with room for the dot's own radius.
  const rx = (SCREEN.w / 2) * 0.86;
  const ry = (SCREEN.h / 2) * 0.86;

  return (
    <svg ref={ref} className="mkLaptop" viewBox={`0 0 ${W} ${H}`} role="img"
         aria-label="A laptop outline with points moving inside the screen, none of them crossing its edge.">
      <rect x={SCREEN.x} y={SCREEN.y} width={SCREEN.w} height={SCREEN.h} rx={SCREEN.r}
            fill="none" stroke="var(--mk-ink)" strokeWidth="2" />
      {/* base and foot */}
      <path d={`M ${SCREEN.x - 42} ${SCREEN.y + SCREEN.h + 26}
                H ${SCREEN.x + SCREEN.w + 42}
                a 6 6 0 0 0 5 -8 l -6 -14 H ${SCREEN.x - 1} l -6 14 a 6 6 0 0 0 5 8 Z`}
            fill="none" stroke="var(--mk-ink)" strokeWidth="2" strokeLinejoin="round" />
      <line x1={cx - 34} y1={SCREEN.y + SCREEN.h + 12} x2={cx + 34} y2={SCREEN.y + SCREEN.h + 12}
            stroke="var(--mk-line)" strokeWidth="3" strokeLinecap="round" />
      {DOTS.map((d, i) => {
        const x = cx + Math.cos(d.a0) * rx * d.k;
        const y = cy + Math.sin(d.a0) * ry * d.k;
        return (
          <g key={i} data-orbit>
            <circle cx={x} cy={y} r={d.r} fill="var(--mk-accent)" opacity="0.75" />
          </g>
        );
      })}
    </svg>
  );
}
