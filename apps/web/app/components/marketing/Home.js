'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import {
  Cpu, MessagesSquare, EyeOff, Download, ArrowRight, Check, Minus,
} from 'lucide-react';
import { Footer, Magnetic, Nav, SectionHead, reduced } from './Chrome';
import CallWindow from './CallWindow';
import Particles from './Particles';
import PrivacyOrbit from './PrivacyOrbit';
import { PLANS } from '../../../lib/plans';

const STEPS = [
  { n: 'STEP ONE', h: 'Install it',
    p: 'One installer for Windows. It sets up the virtual microphone the call app reads, and downloads the models once.' },
  { n: 'STEP TWO', h: 'Take the call',
    p: 'Zoom, Meet, Teams, or a phone on speaker. It listens to the call audio on your machine — it does not join the meeting.' },
  { n: 'STEP THREE', h: 'Read the next line',
    p: 'Their speech arrives as a caption in your language, and yours goes out as a voice in theirs.' },
];

const LANGS = [
  ['French → English', 'Verified', 'ok', 'Measured end to end on real French, both directions.'],
  ['English → French', 'Verified', 'ok', 'Measured end to end; this is the pair the product was built against.'],
  ['English → Spanish', 'Outgoing only', '', 'The Spanish → English model is defective and is not shipped.'],
  ['Hindi ⇄ English', 'Unreviewed', '', 'Runs, but no native speaker has checked the output.'],
  ['English → Arabic', 'Unreviewed', '', 'Runs with glossary protection; unverified by a native speaker.'],
  ['Urdu', 'Deferred', '', 'Set aside deliberately. Benchmarked, not shipped.'],
];

export default function Home() {
  const pinRef = useRef(null);
  const callRef = useRef(null);
  const boothRef = useRef(null);
  const [step, setStep] = useState(0);
  const [fps, setFps] = useState(null);

  useEffect(() => {
    if (reduced()) return;                    // no pinning, no scrub, no smoothing
    let lenis, ctx, raf = 0, killed = false;

    (async () => {
      const [{ default: Lenis }, gsapMod, stMod] = await Promise.all([
        import('lenis'), import('gsap'), import('gsap/ScrollTrigger'),
      ]);
      if (killed) return;
      const gsap = gsapMod.gsap || gsapMod.default;
      const ScrollTrigger = stMod.ScrollTrigger || stMod.default;
      gsap.registerPlugin(ScrollTrigger);

      lenis = new Lenis({ duration: 1.05, smoothWheel: true });
      lenis.on('scroll', ScrollTrigger.update);
      const loop = (t) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
      raf = requestAnimationFrame(loop);

      ctx = gsap.context(() => {
        // Section reveals: 60ms stagger, nothing bounces.
        gsap.utils.toArray('.mkReveal').forEach((el) => {
          gsap.to(el, {
            opacity: 1, y: 0, duration: .7, ease: 'power2.out',
            scrollTrigger: { trigger: el, start: 'top 86%' },
          });
        });
        gsap.utils.toArray('[data-stagger]').forEach((group) => {
          gsap.to(group.querySelectorAll('[data-stagger-item]'), {
            opacity: 1, y: 0, duration: .6, ease: 'power2.out', stagger: 0.06,
            scrollTrigger: { trigger: group, start: 'top 84%' },
          });
        });

        // HOW IT WORKS: pin the call window, flatten and grow it to ~80vw while
        // three steps morph inside it.
        if (pinRef.current && callRef.current) {
          const tl = gsap.timeline({
            scrollTrigger: {
              trigger: pinRef.current, start: 'top top', end: '+=2200',
              pin: true, scrub: 0.6,
              onUpdate: (self) => {
                const p = self.progress;
                setStep(p < 0.36 ? 0 : p < 0.7 ? 1 : 2);
              },
            },
          });
          tl.fromTo(callRef.current,
            { rotateX: 8, rotateY: -10, scale: .86 },
            { rotateX: 0, rotateY: 0, scale: 1, width: 'min(80vw, 1100px)',
              ease: 'none', duration: 1 });
        }

        // BOTH DIRECTIONS: the window splits into the booth.
        if (boothRef.current) {
          gsap.from(boothRef.current, {
            scale: .94, opacity: 0, duration: .8, ease: 'power2.out',
            scrollTrigger: { trigger: boothRef.current, start: 'top 78%' },
          });
        }

        // The "why it is different" icons line-draw on scroll.
        gsap.utils.toArray('.mkGlass svg path, .mkGlass svg circle, .mkGlass svg rect')
          .forEach((p) => {
            const len = typeof p.getTotalLength === 'function' ? p.getTotalLength() : 60;
            gsap.fromTo(p,
              { strokeDasharray: len, strokeDashoffset: len },
              { strokeDashoffset: 0, duration: 1.1, ease: 'power2.out',
                scrollTrigger: { trigger: p.closest('.mkGlass'), start: 'top 82%' } });
          });
      });
    })();

    return () => {
      killed = true;
      cancelAnimationFrame(raf);
      ctx?.revert();
      lenis?.destroy();
    };
  }, []);

  return (
    <div className="site">
      <Nav />

      {/* 1 ---------------------------------------------------------- HERO */}
      <section className="mkHero">
        <div className="mkAurora" aria-hidden="true" />
        <Particles count={2000} onFps={setFps} />
        <div className="mkWrap mkHeroGrid">
          <div>
            <h1 className="mkH1">
              Speak your language.<br />Be heard in <em>theirs</em>.
            </h1>
            <p className="mkSub">
              Live two-way translation on your Zoom, Meet and Teams calls. They
              hear your voice in their language; you read theirs as it is said.
            </p>
            <div className="mkHeroBtns">
              <Magnetic as={Link} href="/download" className="mkBtn lg">
                <Download size={17} /> Download for Windows
              </Magnetic>
              <Link href="/how-it-works" className="mkBtn ghost lg">
                See how it works <ArrowRight size={16} />
              </Link>
            </div>
            <p className="mkNote">
              Speech, translation and voice all run on this machine. Your call
              audio never leaves it.
            </p>
          </div>
          <div className="mkStage">
            <CallWindow mode="loop" ref={null} />
          </div>
        </div>
      </section>

      {/* 2 -------------------------------------------------- HOW IT WORKS */}
      <section className="mkSection" ref={pinRef}>
        <div className="mkWrap">
          <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,320px) minmax(0,1fr)', gap: 48, alignItems: 'center' }}>
            <div>
              <p className="mkEyebrow">How it works</p>
              <div className="mkSteps">
                {STEPS.map((s, i) => (
                  <div key={s.h} className={`mkStep${step === i ? ' on' : ''}`}>
                    <div className="n">{s.n}</div>
                    <h3>{s.h}</h3>
                    <p>{s.p}</p>
                  </div>
                ))}
              </div>
            </div>
            <div className="mkStage" style={{ justifySelf: 'center' }}>
              <div ref={callRef} style={{ width: 'min(520px, 100%)' }}>
                <CallWindow mode="steps" step={step} tilt={false} />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3 ----------------------------------------------- BOTH DIRECTIONS */}
      <section className="mkSection">
        <div className="mkWrap">
          <SectionHead
            eyebrow="Both directions"
            title="They hear you in their language. You read them in yours."
            lead="One call, two lanes. What they say arrives as a caption; what you say is spoken into the virtual microphone their call app is already listening to."
          />
          <div ref={boothRef} style={{ marginTop: 40 }}>
            <CallWindow mode="booth" tilt={false} />
          </div>
        </div>
      </section>

      {/* 4 ------------------------------------------ WHY IT IS DIFFERENT */}
      <section className="mkSection tight">
        <div className="mkWrap">
          <SectionHead eyebrow="Why it is different" title="Three things that are not usual." />
          <div className="mkGrid3" style={{ marginTop: 36 }} data-stagger>
            {[
              [Cpu, 'Runs on your machine',
               'Speech recognition, translation and the voice all run locally. There is no API key to paste and no audio to upload.'],
              [MessagesSquare, 'Captions and voice, both ways',
               'You read them and they hear you. Most tools do one direction, or captions without a voice.'],
              [EyeOff, 'Invisible in screen-share',
               'The overlay is excluded from capture, so what you are reading does not appear in the call you are on.'],
            ].map(([Icon, h, p]) => (
              <article className="mkGlass mkReveal" key={h} data-stagger-item>
                <span className="ic"><Icon size={26} strokeWidth={1.8} /></span>
                <h3>{h}</h3>
                <p>{p}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* 5 -------------------------------------------------------- PRIVACY */}
      <section className="mkSection">
        <div className="mkWrap" style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1fr) minmax(0,1fr)', gap: 56, alignItems: 'center' }}>
          <div className="mkLaptop mkReveal">
            <PrivacyOrbit />
            <div className="base" />
          </div>
          <div>
            <SectionHead eyebrow="Privacy" title="Nothing leaves this machine." />
            <div className="mkKV" style={{ marginTop: 24 }}>
              <div><Check size={17} className="y" /><span>Stored on your computer: the models, your settings, and a usage record of how long each session ran.</span></div>
              <div><Check size={17} className="y" /><span>Sent to our server: session length, language pair and a device name — so your minutes can be counted.</span></div>
              <div><Minus size={17} className="n" /><span>Never sent: your call audio, your microphone, or the text of anything said.</span></div>
              <div><Minus size={17} className="n" /><span>Transcripts are not stored anywhere by default.</span></div>
            </div>
          </div>
        </div>
      </section>

      {/* 6 ------------------------------------------------------ LANGUAGES */}
      <section className="mkSection tight">
        <div className="mkWrap">
          <SectionHead
            eyebrow="Languages"
            title="Only what has been measured."
            lead="This table is the measured status of each pair, not a list of what the models claim to support."
          />
          <table className="mkLangs mkReveal" style={{ marginTop: 32 }}>
            <thead><tr><th>Pair</th><th>Status</th><th>What that means</th></tr></thead>
            <tbody>
              {LANGS.map(([pair, status, cls, note]) => (
                <tr key={pair}>
                  <td>{pair}</td>
                  <td><span className={`mkTag ${cls}`}>{status}</span></td>
                  <td style={{ color: 'var(--mk-muted)' }}>{note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* 7 -------------------------------------------------------- PRICING */}
      <section className="mkSection">
        <div className="mkWrap">
          <SectionHead
            eyebrow="Pricing"
            title="Pay for the minutes you route to the cloud."
            lead="Local captions and translation cost nothing to run, so they are the generous part of every plan."
          />
          <div className="mkPlans" style={{ marginTop: 36 }} data-stagger>
            {Object.entries(PLANS).map(([key, p]) => (
              <article className="mkPlan" key={key} data-stagger-item>
                <h3>{p.name}</h3>
                <div className="price">{p.price}</div>
                <div className="mins">{p.minutes.toLocaleString()} conversation minutes a month</div>
                <p className="inc">{p.includes}</p>
                {key === 'free'
                  ? <Link href="/signup" className="mkBtn">Start free</Link>
                  : <button className="mkBtn" disabled>Coming at launch</button>}
              </article>
            ))}
          </div>
          <div className="mkLater mkReveal">
            <strong style={{ color: 'var(--mk-fg)' }}>Teams</strong>
            <span>— later. Shared billing and per-seat minutes are not built yet.</span>
          </div>
          <p className="mkNote" style={{ marginTop: 16 }}>
            Prices are provisional: the PRD sets them and requires real cost per
            conversation minute to be calculated before launch.
          </p>
        </div>
      </section>

      {/* 8 --------------------------------------------- DOWNLOAD + CLOSING */}
      <section className="mkSection">
        <div className="mkWrap" style={{ textAlign: 'center' }}>
          <h2 className="mkTitle mkReveal" style={{ marginInline: 'auto' }}>
            Put it on the next call.
          </h2>
          <p className="mkLead mkReveal" style={{ marginInline: 'auto', maxWidth: 520 }}>
            Windows 10 and 11. Roughly 1.4 GB once the models are downloaded.
          </p>
          <div className="mkReveal" style={{ display: 'flex', gap: 12, justifyContent: 'center', marginTop: 28, flexWrap: 'wrap' }}>
            <Magnetic as={Link} href="/download" className="mkBtn lg">
              <Download size={17} /> Download for Windows
            </Magnetic>
            <button className="mkBtn ghost lg" disabled>macOS — coming</button>
          </div>
        </div>
      </section>

      <Footer />
      {fps != null ? <span data-fps={fps} hidden /> : null}
    </div>
  );
}
