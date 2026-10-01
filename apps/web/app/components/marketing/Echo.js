'use client';

import { useEffect, useRef } from 'react';
import { reduced } from './Chrome';

/**
 * ECHO - this product's character. Reusable: the marketing home, the app's
 * empty state, and the shape a favicon can be cut from.
 *
 * Deliberately NOT a chrome robot, and deliberately not Thelaywala's mascot -
 * this is a different brand. It is a soft navy capsule with a cyan visor and a
 * headset that is part of the silhouette rather than an accessory sitting on
 * top of it. No arms, no body: it floats, because it is a voice, not a machine
 * with hands.
 *
 * The eyes are the product's own idea: two short waveforms, the same thing the
 * overlay draws when it hears you. They move while it listens and lie almost
 * flat when it is idle, so the character's attention is legible at a glance
 * without a face.
 *
 * state: 'idle' | 'listening' | 'speaking'
 * still: no GSAP at all - for the decorative copy in the floating button, whose
 *        waveform and float ran for the whole life of the page and cost an 83ms
 *        frame during a scroll. The visor still pulses, in CSS.
 */
export default function Echo({ state = 'idle', size = 180, still = false }) {
  const ref = useRef(null);

  useEffect(() => {
    const root = ref.current;
    if (!root || reduced() || still) return;
    let killed = false, ctx;

    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;

      ctx = gsap.context(() => {
        // It floats. Always, in every state - a character that stops moving
        // entirely reads as broken rather than as resting.
        gsap.to('[data-float]', {
          y: -5, duration: 2.6, repeat: -1, yoyo: true, ease: 'sine.inOut',
        });
        gsap.to('[data-glow]', {
          opacity: 0.55, scale: 1.04, transformOrigin: '50% 50%',
          duration: 2.2, repeat: -1, yoyo: true, ease: 'sine.inOut',
        });
      }, root);
    })();

    return () => { killed = true; ctx?.revert(); };
  }, [still]);

  // The waveform bars. Listening animates them; speaking holds them steady and
  // bright; idle lets them lie down.
  useEffect(() => {
    const root = ref.current;
    if (!root || reduced() || still) return;
    let killed = false, ctx;

    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;

      ctx = gsap.context(() => {
        const bars = gsap.utils.toArray('[data-bar]');
        gsap.killTweensOf(bars);
        if (state === 'listening') {
          bars.forEach((b, i) => {
            gsap.to(b, {
              scaleY: 0.35 + ((i * 53) % 90) / 100,
              duration: 0.3 + (i % 3) * 0.09, repeat: -1, yoyo: true,
              ease: 'sine.inOut', delay: i * 0.04, transformOrigin: '50% 50%',
            });
          });
          gsap.to('[data-visor]', { opacity: 1, duration: 0.9, repeat: -1, yoyo: true, ease: 'sine.inOut' });
        } else if (state === 'speaking') {
          gsap.to(bars, { scaleY: 0.62, duration: 0.3, ease: 'power2.out', transformOrigin: '50% 50%' });
          gsap.to('[data-visor]', { opacity: 1, duration: 0.3 });
        } else {
          gsap.to(bars, { scaleY: 0.12, duration: 0.5, ease: 'power2.out', transformOrigin: '50% 50%' });
          gsap.to('[data-visor]', { opacity: 0.82, duration: 0.5 });
        }
      }, root);
    })();

    return () => { killed = true; ctx?.revert(); };
  }, [state, still]);

  return (
    <div ref={ref} className={`mkEcho${still ? ' still' : ''}`} style={{ width: size, height: size }}
         data-state={state} role="img"
         aria-label="Echo, the interpreter's assistant character, wearing a headset">
      <svg viewBox="0 0 180 180" width={size} height={size}>
        <defs>
          <linearGradient id="echoShell" x1="30%" y1="0%" x2="70%" y2="100%">
            <stop offset="0%" stopColor="#1B3C69" />
            <stop offset="55%" stopColor="#132D50" />
            <stop offset="100%" stopColor="#0C1F3A" />
          </linearGradient>
          <linearGradient id="echoVisor" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#67E8F9" />
            <stop offset="55%" stopColor="#22D3EE" />
            <stop offset="100%" stopColor="#0891B2" />
          </linearGradient>
          <linearGradient id="echoCup" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#22D3EE" />
            <stop offset="100%" stopColor="#0E7C92" />
          </linearGradient>
          <radialGradient id="echoGlow" cx="50%" cy="55%">
            <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.45" />
            <stop offset="70%" stopColor="#22D3EE" stopOpacity="0.07" />
            <stop offset="100%" stopColor="#22D3EE" stopOpacity="0" />
          </radialGradient>
          {/* The shell's top highlight: what makes it read as rounded rather
              than as a flat sticker. */}
          <linearGradient id="echoSheen" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.20" />
            <stop offset="45%" stopColor="#FFFFFF" stopOpacity="0.03" />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
          </linearGradient>
          <clipPath id="echoVisorClip">
            <rect x="52" y="74" width="76" height="34" rx="17" />
          </clipPath>
        </defs>

        <ellipse data-glow cx="90" cy="104" rx="74" ry="54" fill="url(#echoGlow)" opacity="0.4" />

        <g data-float>
          {/* Headset band, drawn behind the head so it wraps it. */}
          <path d="M40 92 A50 50 0 0 1 140 92" fill="none" stroke="#0E7C92"
                strokeWidth="9" strokeLinecap="round" opacity="0.9" />
          <path d="M40 92 A50 50 0 0 1 140 92" fill="none" stroke="url(#echoCup)"
                strokeWidth="4.5" strokeLinecap="round" />

          {/* The head: a soft capsule, wider than tall. */}
          <rect x="30" y="52" width="120" height="96" rx="42" fill="url(#echoShell)" />
          <rect x="30" y="52" width="120" height="96" rx="42" fill="url(#echoSheen)" />
          <rect x="30.75" y="52.75" width="118.5" height="94.5" rx="41.25"
                fill="none" stroke="#2C5488" strokeWidth="1.5" opacity="0.7" />

          {/* Ear cups, part of the silhouette. */}
          <rect x="18" y="82" width="22" height="42" rx="11" fill="url(#echoCup)" />
          <rect x="140" y="82" width="22" height="42" rx="11" fill="url(#echoCup)" />
          <rect x="23" y="88" width="12" height="30" rx="6" fill="#0B1524" opacity="0.35" />
          <rect x="145" y="88" width="12" height="30" rx="6" fill="#0B1524" opacity="0.35" />

          {/* Visor, and the waveform "eyes" inside it. */}
          <rect data-visor x="52" y="74" width="76" height="34" rx="17"
                fill="url(#echoVisor)" opacity="0.82" />
          <g clipPath="url(#echoVisorClip)">
            <rect x="52" y="74" width="76" height="14" fill="#FFFFFF" opacity="0.18" />
            <g>
              {[-24, -18, -12, -6].map((dx, i) => (
                <rect key={`l${dx}`} data-bar x={90 + dx - 1.6} y={83} width="3.2" height="16"
                      rx="1.6" fill="#0B1524" opacity="0.85"
                      style={{ transformBox: 'fill-box', transformOrigin: 'center' }} />
              ))}
              {[6, 12, 18, 24].map((dx, i) => (
                <rect key={`r${dx}`} data-bar x={90 + dx - 1.6} y={83} width="3.2" height="16"
                      rx="1.6" fill="#0B1524" opacity="0.85"
                      style={{ transformBox: 'fill-box', transformOrigin: 'center' }} />
              ))}
            </g>
          </g>

          {/* Mic boom: the last thing that says "headset" rather than "helmet". */}
          <path d="M140 116 q14 10 6 24" fill="none" stroke="#0E7C92" strokeWidth="4"
                strokeLinecap="round" />
          <circle cx="145" cy="141" r="5.5" fill="url(#echoCup)" />
        </g>
      </svg>
    </div>
  );
}
