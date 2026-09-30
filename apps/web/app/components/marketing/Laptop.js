'use client';

import Image from 'next/image';
import { useEffect, useRef } from 'react';
import { reduced } from './Chrome';

/* Real caption pairs, the same ones the product produces elsewhere on the page. */
const BUBBLES = [
  { en: 'The deployment must be pushed by Friday.', fr: "Le déploiement doit être poussé d'ici vendredi." },
  { en: 'The pricing works for us.', fr: 'Le prix nous convient.' },
  { en: 'Can we move the delivery date?', fr: 'Pouvons-nous déplacer la date de livraison ?' },
  { en: 'I will send the revised schedule.', fr: "J'enverrai le calendrier révisé." },
];

/**
 * A laptop with the product actually inside it, and captions rising off the
 * screen that never reach the edge of the machine.
 *
 * The containment is the whole argument of this section, so it is enforced by
 * the animation's own numbers rather than by a mask that might be got wrong:
 * every bubble starts inside the screen and its opacity reaches zero while it
 * is still over the screen area. A bubble crossing the laptop's outline would
 * say the opposite of the sentence underneath it.
 */
export default function Laptop() {
  const hostRef = useRef(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host || reduced()) return;
    let killed = false, ctx;

    (async () => {
      const mod = await import('gsap');
      if (killed) return;
      const gsap = mod.gsap || mod.default;
      ctx = gsap.context(() => {
        gsap.utils.toArray('[data-bubble]').forEach((b, n) => {
          gsap.set(b, { opacity: 0, y: 0, x: 0 });
          gsap.to(b, {
            keyframes: [
              { opacity: 0, duration: 0 },
              { opacity: 1, duration: 0.5 },
              // 40px of drift, and gone before it can reach the frame.
              { opacity: 0, y: -40, x: n % 2 ? 16 : -16, duration: 2.1, ease: 'sine.out' },
            ],
            repeat: -1, repeatDelay: 1.2, delay: n * 1.35,
          });
        });
      }, host);
    })();

    return () => { killed = true; ctx?.revert(); };
  }, []);

  return (
    <figure className="mkMachine" ref={hostRef}>
      <div className="mkLid">
        <div className="mkScreen">
          <Image src="/shots/overlay-panel.png" alt="The interpreter overlay during a call, showing captions in both directions."
                 width={920} height={1280} className="mkShot" priority={false} />
          {/* The bubbles live INSIDE the screen and fade out inside it too. */}
          <div className="mkBubbles" aria-hidden="true">
            {BUBBLES.map((b, n) => (
              <div className="mkFloat" data-bubble key={b.en}
                   style={{ left: `${8 + (n % 2) * 34}%`, bottom: `${16 + n * 13}%` }}>
                <span className="or">{b.fr}</span>
                <span className="tr">{b.en}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="mkBase"><span /></div>
      <figcaption className="mkMachineCap">Nothing leaves this machine.</figcaption>
    </figure>
  );
}
