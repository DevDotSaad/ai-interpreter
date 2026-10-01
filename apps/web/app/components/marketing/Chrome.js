'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Languages, Menu, X } from 'lucide-react';

/** Respect the OS setting, and re-check if it changes mid-session. */
export function useReducedMotion() {
  const ref = useRef(false);
  if (typeof window !== 'undefined' && ref.current === false) {
    ref.current = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }
  return ref.current;
}

export function reduced() {
  return typeof window !== 'undefined'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * A button that leans toward the cursor within 80px.
 *
 * Deliberately small: 8px of travel at the edge of the field. The effect is
 * meant to make the button feel reachable, not to make it dodge - a control
 * that visibly moves away from where you clicked is worse than a still one.
 */
export function Magnetic({ as = 'a', className = '', children, ...rest }) {
  const ref = useRef(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || reduced()) return;
    let raf = 0;
    const R = 80;

    const onMove = (e) => {
      const b = el.getBoundingClientRect();
      const dx = e.clientX - (b.left + b.width / 2);
      const dy = e.clientY - (b.top + b.height / 2);
      const d = Math.hypot(dx, dy);
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        if (d > R + Math.max(b.width, b.height) / 2) {
          el.style.transform = '';
          return;
        }
        const k = Math.max(0, 1 - d / (R * 2));
        el.style.transform = `translate(${dx * k * 0.28}px, ${dy * k * 0.28}px)`;
      });
    };
    const onLeave = () => { cancelAnimationFrame(raf); el.style.transform = ''; };

    window.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerleave', onLeave);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerleave', onLeave);
    };
  }, []);

  const Tag = as;
  return <Tag ref={ref} className={className} {...rest}>{children}</Tag>;
}

export function SectionHead({ eyebrow, title, lead, id }) {
  return (
    <header className="mkHead mkReveal" id={id}>
      {eyebrow ? <p className="mkEyebrow">{eyebrow}</p> : null}
      <h2 className="mkTitle">{title}</h2>
      {lead ? <p className="mkLead">{lead}</p> : null}
    </header>
  );
}

/* The page's own sections, in order, for the underline. Only the ones that are
   worth navigating to - the band and the closing call to action are not. */
const SECTIONS = [
  ['how', 'How it works'],
  ['try', 'Try a line'],
  ['languages', 'Languages'],
  ['privacy', 'Privacy'],
  ['pricing', 'Pricing'],
];

/**
 * A floating glass pill.
 *
 * The blur is on the pill and nowhere else: a full-width bar with a backdrop
 * filter repaints the whole strip on every scroll frame, and this one is 1120px
 * of it instead.
 */
export function Nav() {
  const [small, setSmall] = useState(false);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(null);

  useEffect(() => {
    const onScroll = () => setSmall(window.scrollY > 40);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Which section is under the top of the screen. An observer rather than a
  // scroll handler, so nothing measures on a scroll frame.
  useEffect(() => {
    const els = SECTIONS.map(([id]) => document.getElementById(id)).filter(Boolean);
    if (!els.length) return;
    const seen = new Map();
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => seen.set(e.target.id, e.intersectionRatio));
      let best = null, ratio = 0;
      seen.forEach((r, id) => { if (r > ratio) { ratio = r; best = id; } });
      setActive(ratio > 0.08 ? best : null);
    }, { threshold: [0, 0.1, 0.3, 0.6], rootMargin: '-20% 0px -40% 0px' });
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  // A full-screen sheet behind which the page must not scroll.
  useEffect(() => {
    document.documentElement.style.overflow = open ? 'hidden' : '';
    return () => { document.documentElement.style.overflow = ''; };
  }, [open]);

  return (
    <>
      <header className={`mkNav${small ? ' small' : ''}`}>
        <div className="pill">
          <Link href="/" className="brand" onClick={() => setOpen(false)}>
            <span className="glyph"><Languages size={15} strokeWidth={2.4} /></span>
            AI Interpreter
            {/* It is a live-interpreting product; the dot is the one place the
                site says so without words. */}
            <span className="live" aria-hidden="true" />
          </Link>

          <nav className="links">
            {SECTIONS.map(([id, label]) => (
              <a key={id} href={`#${id}`} className={active === id ? 'on' : ''}>{label}</a>
            ))}
          </nav>

          <div className="end">
            <Link href="/login" className="signin">Sign in</Link>
            <Link href="/download" className="mkBtn navcta">Download</Link>
            <button type="button" className="burger" aria-expanded={open}
                    aria-label={open ? 'Close menu' : 'Open menu'}
                    onClick={() => setOpen((v) => !v)}>
              {open ? <X size={20} /> : <Menu size={20} />}
            </button>
          </div>
        </div>
      </header>

      <div className={`mkSheet${open ? ' open' : ''}`} hidden={!open}>
        <nav>
          {SECTIONS.map(([id, label]) => (
            <a key={id} href={`#${id}`} onClick={() => setOpen(false)}>{label}</a>
          ))}
          <Link href="/faq" onClick={() => setOpen(false)}>FAQ</Link>
          <Link href="/login" onClick={() => setOpen(false)}>Sign in</Link>
        </nav>
        <Link href="/download" className="mkBtn lg" onClick={() => setOpen(false)}>
          Download for Windows
        </Link>
      </div>
    </>
  );
}

export function Footer() {
  return (
    <footer className="mkFoot">
      <div className="mkWrap">
        <div className="cols">
          {/* The brand comes first and sits on the same x as the header logo:
              both are the first child of a .mkWrap. It used to be the last
              column, pushed to the right-hand edge. */}
          <div className="col brand">
            <Link href="/" className="wordmark">
              <span className="glyph"><Languages size={15} strokeWidth={2.4} /></span>
              AI Interpreter
            </Link>
            <p>Real-time interpreting for online calls, processed on your own machine.</p>
            <p className="by">Built by Thelaywala · Karachi</p>
          </div>
          <div className="col">
            <h4>Product</h4>
            <Link href="/how-it-works">How it works</Link>
            <Link href="/languages">Languages</Link>
            <Link href="/pricing">Pricing</Link>
            <Link href="/download">Download</Link>
          </div>
          <div className="col">
            <h4>Company</h4>
            <a href="https://thelaywala.com" target="_blank" rel="noreferrer">Thelaywala</a>
            <Link href="/privacy">Privacy</Link>
            <Link href="/faq">FAQ</Link>
          </div>
          <div className="col">
            <h4>Account</h4>
            <Link href="/login">Sign in</Link>
            <Link href="/signup">Sign up</Link>
          </div>
        </div>
        <div className="bar">
          <span>© {new Date().getFullYear()} Thelaywala</span>
          <span className="spacer" />
          <Link href="/privacy">Privacy</Link>
          <Link href="/terms">Terms</Link>
        </div>
      </div>
    </footer>
  );
}
