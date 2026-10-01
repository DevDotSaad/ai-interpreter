'use client';

import Image from 'next/image';
import { useEffect, useRef, useState } from 'react';
import { Mic, MicOff, Video, MonitorUp, PhoneOff } from 'lucide-react';
import { reduced } from './Chrome';

/* Four lines of a real conversation, and which tile is speaking for each. The
   French is real French and the English is what the product would put on
   screen - not copy written to look like output. */
export const LINES = [
  { tile: 0, fr: "Le client a dit que le déploiement doit être poussé sur AWS d'ici vendredi.",
    en: 'The client said the deployment must be pushed to AWS by Friday.' },
  { tile: 2, fr: 'Le prix nous convient, mais le calendrier est serré.',
    en: 'The pricing works for us, but the timeline is tight.' },
  { tile: 1, fr: 'Pouvons-nous déplacer la date de livraison à la fin du mois ?',
    en: 'Could we move the delivery date to the end of the month?' },
  { tile: 3, fr: "J'enverrai le calendrier révisé cet après-midi.",
    en: 'I will send the revised schedule this afternoon.' },
];

/* Unbranded on purpose: it should read as "a video call", not as a particular
   company's product being impersonated. */
const TILES = [
  { src: '/people/tile-1.webp', name: 'Camille' },
  { src: '/people/tile-2.webp', name: 'Mathis' },
  { src: '/people/tile-3.webp', name: 'Aisha' },
  { src: '/people/tile-4.webp', name: 'Léa' },
];

const WAVE = [4, 9, 14, 7, 12, 5, 10, 6];

/**
 * The hero: a mock call with the product's overlay floating over it.
 *
 * Two separate 3D layers on purpose. The call window is tilted into the page;
 * the overlay sits 60px closer to the viewer on its own plane and drifts the
 * OTHER way under the mouse. That opposition is what sells it as a thing
 * hovering above the call rather than a sticker printed on it.
 */
export default function CallWindow({ priority = false }) {
  const stageRef = useRef(null);
  const crossRef = useRef(null);
  const winRef = useRef(null);
  const overlayRef = useRef(null);
  const [i, setI] = useState(0);
  const [typed, setTyped] = useState('');
  const [cards, setCards] = useState([]);
  const [speaking, setSpeaking] = useState(false);
  // Bumped when a caption lands, to replay the crossing wave.
  const [wave, setWave] = useState(0);

  // ---- mouse parallax, opposed between the two layers --------------------
  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || reduced()) return;
    let raf = 0;
    // Measured once and on resize, not on every pointermove: reading a rect
    // forces layout, and this handler fires hundreds of times a second.
    let b = stage.getBoundingClientRect();
    let onScreen = true;
    const remeasure = () => { b = stage.getBoundingClientRect(); };
    const io = new IntersectionObserver(([e]) => {
      onScreen = e.isIntersecting;
      if (onScreen) remeasure();
    }, { threshold: 0 });
    io.observe(stage);
    window.addEventListener('resize', remeasure);
    window.addEventListener('scroll', remeasure, { passive: true });

    const onMove = (e) => {
      // Nothing to parallax when the hero has scrolled away.
      if (!onScreen) return;
      const x = (e.clientX - (b.left + b.width / 2)) / (b.width / 2);
      const y = (e.clientY - (b.top + b.height / 2)) / (b.height / 2);
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const cx = Math.max(-1, Math.min(1, x));
        const cy = Math.max(-1, Math.min(1, y));
        if (winRef.current) {
          winRef.current.style.transform =
            `rotateY(${-8 + cx * 3}deg) rotateX(${4 - cy * 3}deg)`;
        }
        if (overlayRef.current) {
          // Opposite direction, and further from the page.
          overlayRef.current.style.transform =
            `translateZ(60px) translate(${-cx * 14}px, ${-cy * 10}px) rotate(${-cx * 1}deg)`;
        }
      });
    };
    const onLeave = () => {
      cancelAnimationFrame(raf);
      if (winRef.current) winRef.current.style.transform = '';
      if (overlayRef.current) overlayRef.current.style.transform = '';
    };
    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerleave', onLeave);
    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      window.removeEventListener('resize', remeasure);
      window.removeEventListener('scroll', remeasure);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerleave', onLeave);
    };
  }, []);

  /* Replay the crossing line without rebuilding it.
   *
   * It used to be keyed on the counter, which tore down the whole SVG - defs,
   * gradient and all - and built it again for every sentence. That showed up as
   * a 100ms frame in the middle of a scroll; dropping the element and
   * restarting the animation instead takes it to 17ms. */
  useEffect(() => {
    const path = crossRef.current?.querySelector('path');
    if (!path || !wave || reduced()) return;
    path.style.animation = 'none';
    void path.getBoundingClientRect();      // one reflow, so it can start again
    path.style.animation = '';
  }, [wave]);

  // ---- the loop ----------------------------------------------------------
  useEffect(() => {
    let cancelled = false;
    const timers = [];
    const wait = (ms) => new Promise((r) => timers.push(setTimeout(r, ms)));

    if (reduced()) {
      setTyped(LINES[1].fr);
      setCards([{ ...LINES[0], id: 'a' }, { ...LINES[1], id: 'b' }]);
      return;
    }

    (async () => {
      for (let n = 0; !cancelled; n = (n + 1) % LINES.length) {
        const line = LINES[n];
        setI(n);
        setTyped('');
        setSpeaking(false);
        await wait(520);                         // the tile takes the floor first
        for (let c = 1; c <= line.fr.length && !cancelled; c += 2) {
          setTyped(line.fr.slice(0, c));
          await wait(17);
        }
        if (cancelled) return;
        await wait(340);
        setCards((prev) => [...prev, { ...line, id: `${n}-${Date.now()}` }].slice(-2));
        setWave((w) => w + 1);          // the line crosses the frame as the card arrives
        await wait(380);
        setSpeaking(true);
        await wait(1400);
        setSpeaking(false);
        await wait(700);
      }
    })();
    return () => { cancelled = true; timers.forEach(clearTimeout); };
  }, []);

  return (
    <div className="mkCallStage" ref={stageRef}>
      {/* ---------------------------------------------- the call itself */}
      <div className="mkVideoWin" ref={winRef}>
        <div className="mkVideoBar">
          <i /><i /><i />
          <span className="lbl">Weekly sync · 4 people</span>
        </div>
        <div className="mkTiles">
          {TILES.map((t, n) => (
            <div className={`mkTile${n === i ? ' talking' : ''}`} key={t.name}>
              <Image src={t.src} alt="" width={480} height={360}
                     sizes="(max-width: 720px) 45vw, 260px"
                     priority={priority && n < 2} />
              <span className="nm">
                {n === i ? <Mic size={11} strokeWidth={2.4} /> : <MicOff size={11} strokeWidth={2.4} />}
                {t.name}
              </span>
            </div>
          ))}
        </div>
        {/* The line crossing the frame: it leaves the tile that is speaking in a
            muted navy and arrives on the far side cyan, because by then it has
            been through the thing in the middle. Above the tiles, below the
            overlay's cards. */}
        <svg className="mkCross" viewBox="0 0 600 300" preserveAspectRatio="none"
             aria-hidden="true" ref={crossRef}>
          <defs>
            <linearGradient id="mkCrossGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#1E3A5F" />
              <stop offset="42%" stopColor="#2C5488" />
              <stop offset="62%" stopColor="#22D3EE" />
              <stop offset="100%" stopColor="#67E8F9" />
            </linearGradient>
          </defs>
          <path d="M 18 196 q 22 -26 44 0 t 44 0 t 44 0 t 44 0 t 44 0 t 44 0
                   t 44 0 t 44 0 t 44 0 t 44 0 t 44 0 t 44 0"
                fill="none" stroke="url(#mkCrossGrad)" strokeWidth="2.5"
                strokeLinecap="round" pathLength="100" />
        </svg>

        <div className="mkVideoTools" aria-hidden="true">
          <span><Mic size={15} /></span>
          <span><Video size={15} /></span>
          <span><MonitorUp size={15} /></span>
          <span className="leave"><PhoneOff size={15} /></span>
        </div>
      </div>

      {/* ------------------------------- the product, on its own layer */}
      <div className="mkOverlayLayer" ref={overlayRef}>
        <div className="mkGlowPool" aria-hidden="true">
          {/* Sparkles live in this box, so they read as the overlay's own
              atmosphere rather than as weather over the whole page. 20 rather
              than 34: each one is an independently animated element, and the
              difference is not visible while the cost is. */}
          {Array.from({ length: 20 }).map((_, n) => (
            <i key={n} style={{
              left: `${(n * 37) % 100}%`, top: `${(n * 61) % 100}%`,
              animationDelay: `${(n % 11) * 0.42}s`,
              animationDuration: `${2.6 + (n % 5) * 0.55}s`,
            }} />
          ))}
        </div>

        <div className="mkStrip">
          <span className="mkDot" />
          <span className="mkState">Listening</span>
          <span className="mkPair">FR → EN</span>
          <span className="mkTime">04:12</span>
        </div>

        <div className="mkTyping"><b>{typed}</b><span className="mkCaret" /></div>

        <div className="mkCards">
          {cards.map((c) => (
            <div className="mkCard" key={c.id}>
              <div className="tr">{c.en}</div>
              <div className="or">{c.fr}</div>
            </div>
          ))}
        </div>

        <div className="mkSpokenRow">
          <div className={`mkWave${speaking ? ' on' : ''}`} aria-hidden="true">
            {WAVE.map((h, n) => <i key={n} style={{ height: speaking ? h + 4 : 4 }} />)}
          </div>
          {speaking ? <span className="mkSpoken">spoken</span> : null}
        </div>
      </div>
    </div>
  );
}
