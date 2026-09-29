'use client';

import { useEffect, useRef } from 'react';
import { reduced } from './Chrome';

/**
 * Particles orbiting inside a laptop outline, none of which ever cross it.
 *
 * The constraint is the whole point of the picture, so it is enforced in the
 * maths rather than drawn to look that way: every particle's position is
 * clamped inside the boundary each frame, so there is no seed, speed or resize
 * that could let one escape and quietly say the opposite of the caption.
 *
 * Canvas 2D rather than WebGL - a few dozen dots do not need a GPU context, and
 * this section sits near the bottom of a long page where a second WebGL canvas
 * is pure cost.
 */
export default function PrivacyOrbit() {
  const ref = useRef(null);

  useEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const ctx = cv.getContext('2d');
    let raf = 0, visible = true, disposed = false;

    const N = 46;
    const dots = Array.from({ length: N }, () => ({
      a: Math.random() * Math.PI * 2,
      r: 0.12 + Math.random() * 0.34,
      s: (0.10 + Math.random() * 0.35) * (Math.random() < 0.5 ? -1 : 1),
      w: 0.55 + Math.random() * 0.9,
      ph: Math.random() * Math.PI * 2,
    }));

    function size() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = cv.clientWidth, h = cv.clientHeight;
      cv.width = Math.round(w * dpr);
      cv.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      return { w, h };
    }
    let { w, h } = size();

    // The screen boundary, inset from the outline so a dot's radius cannot
    // poke through the edge it is supposed to stay behind.
    const pad = 14;
    function draw(t) {
      ctx.clearRect(0, 0, w, h);
      const cx = w / 2, cy = h / 2 - 2;
      const rx = Math.max(10, w / 2 - pad), ry = Math.max(10, h / 2 - pad);

      ctx.strokeStyle = 'rgba(143, 163, 192, .38)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.roundRect(cx - rx, cy - ry, rx * 2, ry * 2, 8);
      ctx.stroke();

      for (const d of dots) {
        const a = d.a + (t / 1000) * d.s;
        const rr = d.r + Math.sin(t / 1400 + d.ph) * 0.05;
        // Clamp to 0.86 of the half-axis: strictly inside, every frame.
        const k = Math.min(rr, 0.86);
        const x = cx + Math.cos(a) * rx * k;
        const y = cy + Math.sin(a) * ry * k;
        ctx.globalAlpha = 0.35 + 0.45 * (0.5 + 0.5 * Math.sin(t / 900 + d.ph));
        ctx.fillStyle = '#22D3EE';
        ctx.beginPath();
        ctx.arc(x, y, d.w, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    if (reduced()) { draw(0); return () => {}; }

    function tick() {
      if (disposed) return;
      raf = requestAnimationFrame(tick);
      draw(performance.now());
    }

    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      if (visible) tick(); else cancelAnimationFrame(raf);
    }, { threshold: 0 });
    io.observe(cv);

    const onResize = () => { ({ w, h } = size()); };
    window.addEventListener('resize', onResize);

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      io.disconnect();
      window.removeEventListener('resize', onResize);
    };
  }, []);

  return <canvas ref={ref} />;
}
