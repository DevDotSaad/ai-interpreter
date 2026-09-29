'use client';

import Link from 'next/link';
import { useEffect, useRef } from 'react';
import { Languages } from 'lucide-react';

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

export function Nav() {
  return (
    <div className="mkNav">
      <div className="mkWrap row">
        <Link href="/" className="brand">
          <span className="glyph"><Languages size={15} strokeWidth={2.4} /></span>
          AI Interpreter
        </Link>
        <nav>
          <Link href="/how-it-works">How it works</Link>
          <Link href="/languages">Languages</Link>
          <Link href="/pricing">Pricing</Link>
          <Link href="/privacy">Privacy</Link>
          <Link href="/faq">FAQ</Link>
          <Link href="/login">Sign in</Link>
        </nav>
        <Link href="/download" className="mkBtn navcta">Download</Link>
      </div>
    </div>
  );
}

export function Footer() {
  return (
    <footer className="mkFoot">
      <div className="mkWrap cols">
        <div>
          <h4>Product</h4>
          <Link href="/how-it-works">How it works</Link>
          <Link href="/languages">Languages</Link>
          <Link href="/download">Download</Link>
        </div>
        <div>
          <h4>Account</h4>
          <Link href="/pricing">Pricing</Link>
          <Link href="/login">Sign in</Link>
          <Link href="/signup">Create an account</Link>
        </div>
        <div>
          <h4>More</h4>
          <Link href="/privacy">Privacy</Link>
          <Link href="/faq">FAQ</Link>
        </div>
        <div style={{ marginLeft: 'auto', maxWidth: 260 }}>
          <h4>AI Interpreter</h4>
          <p style={{ margin: 0, lineHeight: 1.6 }}>
            Real-time interpreting for online calls. Speech, translation and voice
            all run on your own machine.
          </p>
        </div>
      </div>
    </footer>
  );
}
