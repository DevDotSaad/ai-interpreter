'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Cpu, MessagesSquare, EyeOff, Download, ArrowRight, Check, Minus } from 'lucide-react';
import { Footer, Magnetic, Nav, reduced } from './Chrome';
import CallWindow from './CallWindow';
import MorphWord from './MorphWord';
import Laptop from './Laptop';
import EchoSection from './EchoSection';
import SeeItLive from './SeeItLive';
import { InstallScene, TheySpeakScene, AnswerScene, UseCases } from './Scenes';
import EndOfCall from './EndOfCall';
import { PLANS } from '../../../lib/plans';

/* The page is one call, and these are its timecodes. Every section is a moment
   in that call rather than a feature block, so the eyebrow is the clock. */
const MOMENTS = [
  { tc: '00:00', what: 'Install' },
  { tc: '00:14', what: 'They speak' },
  { tc: '01:02', what: 'You answer' },
  { tc: '02:30', what: 'On your machine' },
  { tc: '03:45', what: 'End of call' },
];

const LANGS = [
  ['French → English', 'Verified', 'ok', 'Measured end to end on real French speech, both directions.'],
  ['English → French', 'Verified', 'ok', 'The pair the product was built and measured against.'],
  ['English → Spanish', 'Outgoing only', '', 'Spanish → English is not shipped: that model is defective.'],
  ['Hindi ⇄ English', 'Unreviewed', '', 'It runs. No native speaker has checked the output.'],
  ['English → Arabic', 'Unreviewed', '', 'Runs with glossary protection. Unverified by a native speaker.'],
  ['Urdu', 'Deferred', '', 'Set aside deliberately. Benchmarked, not shipped.'],
];

function Moment({ i, title, lead, children }) {
  const m = MOMENTS[i];
  return (
    <section className="mkSection" data-moment={i}>
      <div className="mkWrap">
        <div className="mkWithRail">
          <div />
          <div>
            <p className="mkEyebrow mkReveal"><span className="tc">{m.tc}</span> {m.what}</p>
            <h2 className="mkTitle mkReveal">{title}</h2>
            {lead ? <p className="mkLead mkReveal">{lead}</p> : null}
            {children}
          </div>
        </div>
      </div>
    </section>
  );
}

export default function Home() {
  const stageRef = useRef(null);
  const railRef = useRef(null);
  const railFillRef = useRef(null);
  const topFillRef = useRef(null);
  const boothPinRef = useRef(null);
  const laneLRef = useRef(null);
  const laneRRef = useRef(null);
  const [active, setActive] = useState(0);
  const [stuck, setStuck] = useState(false);

  // The nav is flat on the paper until the page moves under it.
  useEffect(() => {
    const onScroll = () => setStuck(window.scrollY > 40);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Cards light their border where the cursor is. One listener on the document
  // rather than one per card: there are a dozen of them and they come and go
  // with the reveals.
  useEffect(() => {
    if (reduced()) return;
    let raf = 0;
    const onMove = (e) => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const card = e.target instanceof Element
          ? e.target.closest('.mkFlat, .mkPlan') : null;
        if (!card) return;
        const b = card.getBoundingClientRect();
        card.style.setProperty('--mx', `${e.clientX - b.left}px`);
        card.style.setProperty('--my', `${e.clientY - b.top}px`);
      });
    };
    document.addEventListener('pointermove', onMove, { passive: true });
    return () => { cancelAnimationFrame(raf); document.removeEventListener('pointermove', onMove); };
  }, []);

  useEffect(() => {
    if (reduced()) {
      // No triggers will run, so the rail has to be shown outright.
      railRef.current?.classList.add('on');
      return;
    }
    let lenis, ctx, raf = 0, killed = false;

    (async () => {
      const [{ default: Lenis }, gsapMod, stMod] = await Promise.all([
        import('lenis'), import('gsap'), import('gsap/ScrollTrigger'),
      ]);
      if (killed) return;
      const gsap = gsapMod.gsap || gsapMod.default;
      const ScrollTrigger = stMod.ScrollTrigger || stMod.default;
      gsap.registerPlugin(ScrollTrigger);
      // Outside production only: lets a capture refresh trigger positions
      // after it has interfered with the page (destroying Lenis changes the
      // scroll height, which invalidates every cached start/end).
      if (process.env.NODE_ENV !== 'production') window.ScrollTrigger = ScrollTrigger;

      lenis = new Lenis({ duration: 1.05, smoothWheel: true });
      // Exposed outside production so a scroll-driven animation can be measured
      // deterministically. window.scrollTo does not work while Lenis is running:
      // it owns the scroll position and writes its own value back on the next
      // frame, which made three capture runs disagree with each other.
      if (process.env.NODE_ENV !== 'production') window.__lenis = lenis;
      lenis.on('scroll', ScrollTrigger.update);
      const loop = (t) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
      raf = requestAnimationFrame(loop);

      // The overlay screenshot in the privacy section decodes after this runs
      // and changes the page height, which leaves every trigger measured
      // against a layout that no longer exists. Without this the end-of-call
      // stages fired at the wrong scroll positions on mobile.
      if (document.readyState !== 'complete') {
        window.addEventListener('load', () => ScrollTrigger.refresh(), { once: true });
      }
      Promise.all(Array.from(document.images)
        .filter((img) => !img.complete)
        .map((img) => img.decode().catch(() => {})))
        .then(() => ScrollTrigger.refresh());

      ctx = gsap.context(() => {
        gsap.utils.toArray('.mkReveal').forEach((el) => {
          gsap.to(el, {
            opacity: 1, y: 0, duration: .7, ease: 'power2.out',
            scrollTrigger: { trigger: el, start: 'top 88%' },
          });
        });
        gsap.utils.toArray('[data-stagger]').forEach((g) => {
          gsap.to(g.querySelectorAll('[data-stagger-item]'), {
            opacity: 1, y: 0, duration: .6, ease: 'power2.out', stagger: 0.06,
            scrollTrigger: { trigger: g, start: 'top 86%' },
          });
        });

        // The stage travels to the centre of the content column as it flattens,
        // and arrives as the window the first moment of the call is looking at.
        // It used to only un-tilt, which left it parked against the right edge
        // doing nothing while the page moved on without it.
        //
        // Only above 1100px: below that the stage is already full width under
        // the text, so there is nowhere to travel to.
        gsap.matchMedia().add('(min-width: 1101px)', () => {
          const stage = stageRef.current;
          if (!stage) return;

          // Measured, not guessed: how far left the stage has to move for its
          // centre to sit on the content column's centre. Read at refresh time
          // and again on resize, because both rects depend on the viewport.
          const travel = () => {
            const wrap = document.querySelector('.mkHero .mkWrap');
            const cell = stage.offsetParent;               // .mkHeroStage
            if (!wrap || !cell) return 0;
            // offsetLeft/offsetWidth, NOT getBoundingClientRect: the rect of a
            // rotated element is its PROJECTED box, which is narrower than the
            // real one, and measuring against it landed the stage 12px left of
            // the column centre once it had flattened out.
            const centreNow = cell.getBoundingClientRect().left
                            + stage.offsetLeft + stage.offsetWidth / 2;
            const w = wrap.getBoundingClientRect();
            return (w.left + w.width / 2) - centreNow;
          };

          const travelTween = gsap.to(stage, {
            rotateY: 0, rotateX: 0, scale: 1.06,
            x: travel,
            ease: 'power2.out',           // the last stretch settles, not snaps
            scrollTrigger: {
              trigger: '.mkHero', start: 'top top',
              endTrigger: '[data-moment="0"]', end: 'top top',
              scrub: 0.6, invalidateOnRefresh: true,
            },
          });
          // Exposed outside production so the travel can be measured by driving
          // the tween itself. Measuring it by scrolling was unreliable: Lenis
          // owns the scroll position and writes its own value back, so three
          // identical runs gave three different answers.
          if (process.env.NODE_ENV !== 'production') window.__stageTween = travelTween;

          // The shadow is long because the window is tilted away from the page.
          // Flat on the paper, it should not still be throwing one.
          gsap.to(stage.querySelector('.mkCall'), {
            boxShadow: '0 18px 40px -28px rgba(34, 211, 238, .5), '
                     + '0 10px 26px -20px rgba(19, 45, 80, .35)',
            ease: 'power2.out',
            scrollTrigger: {
              trigger: '.mkHero', start: 'top top',
              endTrigger: '[data-moment="0"]', end: 'top top', scrub: 0.6,
            },
          });
        });

        // The rail belongs to the call, not to the hero: it only appears once
        // the hero has left. It was fixed from the first paint and drew itself
        // straight across the headline.
        if (railRef.current) {
          ScrollTrigger.create({
            // Tied to the first timecode, not to the hero leaving. The rail
            // is the CALL's clock, and the assistant section sits before the
            // call starts - anchoring it to the hero put a fixed rail at x=130
            // straight through the orb, which sits at 130-275.
            trigger: '[data-moment="0"]', start: 'top 62%',
            onEnter: () => railRef.current.classList.add('on'),
            onLeaveBack: () => railRef.current.classList.remove('on'),
          });
        }

        // The playhead, and which moment is lit.
        const marks = gsap.utils.toArray('[data-moment]');
        ScrollTrigger.create({
          trigger: 'body', start: 'top top', end: 'bottom bottom', scrub: true,
          onUpdate: (self) => {
            const p = Math.max(0, Math.min(1, self.progress));
            if (railFillRef.current) railFillRef.current.style.height = `${p * 100}%`;
            if (topFillRef.current) topFillRef.current.style.width = `${p * 100}%`;
          },
        });
        // One rule, evaluated on every update: the active moment is the LAST
        // one whose top has passed the middle of the viewport. A trigger per
        // section left two of them active at once on a tall section, and the
        // last to fire won - which lit "03:45 End of call" while the reader was
        // still on "02:30 On your machine".
        ScrollTrigger.create({
          trigger: 'body', start: 'top top', end: 'bottom bottom', scrub: true,
          onUpdate: () => {
            const mid = window.innerHeight * 0.5;
            let i = 0;
            marks.forEach((el, n) => {
              if (el.getBoundingClientRect().top <= mid) i = n;
            });
            setActive(i);
          },
        });

        // BOTH DIRECTIONS: the lanes come in from opposite sides and meet.
        if (boothPinRef.current) {
          gsap.timeline({
            scrollTrigger: {
              trigger: boothPinRef.current, start: 'top top', end: '+=1400',
              pin: true, scrub: 0.6,
            },
          })
            .fromTo(laneLRef.current, { xPercent: -120, opacity: 0 },
                    { xPercent: 0, opacity: 1, ease: 'none' }, 0)
            .fromTo(laneRRef.current, { xPercent: 120, opacity: 0 },
                    { xPercent: 0, opacity: 1, ease: 'none' }, 0);
        }

        // The 40px line icons draw themselves in.
        gsap.utils.toArray('.mkFlat svg path, .mkFlat svg rect, .mkFlat svg circle, .mkFlat svg line')
          .forEach((p) => {
            const len = typeof p.getTotalLength === 'function' ? p.getTotalLength() : 80;
            gsap.fromTo(p,
              { strokeDasharray: len, strokeDashoffset: len },
              { strokeDashoffset: 0, duration: 1.2, ease: 'power2.out',
                scrollTrigger: { trigger: p.closest('.mkFlat'), start: 'top 84%' } });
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
    <div className={`site${stuck ? ' scrolled' : ''}`}>
      <span className="mkBlob" aria-hidden="true" />
      <div className="mkRailTop" aria-hidden="true"><i ref={topFillRef} /></div>
      <Nav />

      {/* ------------------------------------------------------------ HERO */}
      <header className="mkHero">
        <div className="mkWrap mkHeroGrid">
          <div className="mkHeroCopy">
          <h1 className="mkH1">
            Speak your language.<br />
            Be heard in <MorphWord />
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
          <p className="mkTrust">Built by Thelaywala · Karachi · PSEB certified</p>
          </div>
          <div className="mkHeroStage">
            <div className="mkStageInner" ref={stageRef}>
              <CallWindow />
            </div>
          </div>
        </div>
      </header>

      <SeeItLive />

      <EchoSection />

      {/* Fixed, and rendered once: it is the clock for the whole page. */}
      <aside className="mkRail" ref={railRef} aria-label="Where you are in the call">
        <ol>
          <span className="mkRailFill" ref={railFillRef} aria-hidden="true" />
          {MOMENTS.map((m, i) => (
            <li key={m.tc} className={i === active ? 'on' : ''}>
              <span className="tc">{m.tc}</span>
              <span className="what">{m.what}</span>
            </li>
          ))}
        </ol>
      </aside>

      {/* 00:00 ------------------------------------------------- INSTALL */}
      <Moment i={0}
        title="One installer, then it is just there."
        lead="It sets up the virtual microphone your call app reads as an input and downloads the models once. No keys to paste, no drivers to choose, and nothing to configure before the first call.">
        <div className="mkReveal" style={{ marginTop: 28, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          {['Zoom', 'Meet', 'Teams', 'A phone on speaker'].map((s) => (
            <span key={s} className="mkTag">{s}</span>
          ))}
        </div>
        <div className="mkReveal" style={{ marginTop: 36 }}><InstallScene /></div>
      </Moment>

      {/* 00:14 --------------------------------------------- THEY SPEAK */}
      <Moment i={1}
        title="They speak. You read it."
        lead="Their sentence arrives as a caption in your language a couple of seconds after they finish it — and is read aloud to you if you want it to be.">
        <div className="mkReveal" style={{ marginTop: 32 }}><TheySpeakScene /></div>
      </Moment>

      {/* 01:02 ------------------------------------ YOU ANSWER (pinned) */}
      <section className="mkSection" data-moment={2} style={{ paddingBottom: 0 }}>
        <div className="mkWrap">
          <div className="mkWithRail">
            <div />
            <div>
              <p className="mkEyebrow mkReveal"><span className="tc">01:02</span> You answer</p>
              <h2 className="mkTitle mkReveal">They hear you in their language. You read them in yours.</h2>
              <p className="mkLead mkReveal">
                One call, two lanes. What you say is spoken into the virtual
                microphone their call app is already listening to.
              </p>
              <div className="mkReveal" style={{ marginTop: 36 }}><AnswerScene /></div>
            </div>
          </div>
        </div>
      </section>
      <div className="mkBoothPin" ref={boothPinRef}>
        <div className="mkBooth">
          <div className="mkLaneL" ref={laneLRef}>
            <div className="mkColhead">Them</div>
            <div className="mkCards">
              <div className="mkCard">
                <div className="tr">Could we move the delivery date to the end of the month?</div>
                <div className="or">Pouvons-nous déplacer la date de livraison à la fin du mois ?</div>
              </div>
            </div>
          </div>
          <div className="mkLaneR" ref={laneRRef}>
            <div className="mkColhead">You</div>
            <div className="mkCards">
              <div className="mkCard you">
                <div className="tr">Je vous envoie le calendrier révisé cet après-midi.</div>
                <div className="or">I will send you the revised schedule this afternoon.</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ------------------------------------------------- USE CASES */}
      <section className="mkSection tight">
        <div className="mkWrap">
          <div className="mkWithRail">
            <div />
            <div>
              <h2 className="mkTitle mkReveal">The same call, in three places.</h2>
              <p className="mkLead mkReveal">
                Illustrative. These are the kinds of call the language pairs
                above were measured on.
              </p>
              <div className="mkReveal" style={{ marginTop: 32 }}><UseCases /></div>
            </div>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------ WHY DIFFERENT */}
      <section className="mkSection">
        <div className="mkWrap">
          <div className="mkWithRail">
            <div />
            <div>
              <h2 className="mkTitle mkReveal">Three things that are not usual.</h2>
              <div className="mkGrid3" style={{ marginTop: 36 }} data-stagger>
                {[
                  [Cpu, 'Runs on your machine',
                   'Speech recognition, translation and the voice all run locally. There is no API key to paste and no audio to upload.'],
                  [MessagesSquare, 'Captions and voice, both ways',
                   'You read them and they hear you. Most tools do one direction, or captions without a voice.'],
                  [EyeOff, 'Invisible in screen-share',
                   'The overlay is excluded from capture, so what you are reading does not appear in the call you are on.'],
                ].map(([Icon, h, p]) => (
                  <article className="mkFlat" key={h} data-stagger-item>
                    <span className="ic"><Icon size={40} strokeWidth={1.4} /></span>
                    <h3>{h}</h3>
                    <p>{p}</p>
                  </article>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 02:30 -------------------------------------------------- PRIVACY */}
      {/* Full-bleed navy: the one place the page goes dark, because this is the
          one claim that is about the machine rather than the call. */}
      <section className="mkSection mkBand" data-moment={3}>
        <div className="mkWrap">
          <div className="mkWithRail">
            <div />
            <div className="mkPrivacy">
              <div className="mkReveal"><Laptop /></div>
              <div>
                <p className="mkEyebrow mkReveal"><span className="tc">02:30</span> On your machine</p>
                <h2 className="mkTitle mkReveal">Your machine is where it all happens.</h2>
                <div className="mkKV mkReveal">
                  <div><Check size={18} className="y" /><span>Stored here: the models, your settings, and a record of how long each session ran.</span></div>
                  <div><Check size={18} className="y" /><span>Sent to our server: session length, language pair and a device name — so your minutes can be counted.</span></div>
                  <div><Minus size={18} className="n" /><span>Never sent: your call audio, your microphone, or the text of anything said.</span></div>
                  <div><Minus size={18} className="n" /><span>Transcripts are not stored anywhere by default.</span></div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------ LANGUAGES */}
      <section className="mkSection">
        <div className="mkWrap">
          <div className="mkWithRail">
            <div />
            <div>
              <h2 className="mkTitle mkReveal">Only what has been measured.</h2>
              <p className="mkLead mkReveal">
                The measured status of each pair — not a list of what the models claim to support.
              </p>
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
          </div>
        </div>
      </section>

      {/* 03:45 ------------------------------------- END OF CALL / PRICING */}
      <section className="mkSection" data-moment={4}>
        <div className="mkWrap">
          <div className="mkWithRail">
            <div />
            <div>
              <p className="mkEyebrow mkReveal"><span className="tc">03:45</span> End of call</p>
              <h2 className="mkTitle mkReveal">When the call ends, it&rsquo;s saved. What was said is not.</h2>
              <p className="mkLead mkReveal">
                The session is written down as a length and a language pair. The
                words themselves are never stored, here or anywhere.
              </p>
              <EndOfCall />

              <h2 className="mkTitle mkReveal" style={{ marginTop: 96 }}>
                Pay for the minutes you route to the cloud.
              </h2>
              <p className="mkLead mkReveal">
                Local captions and translation cost nothing to run, so they are
                the generous part of every plan.
              </p>
              <div className="mkPlans" style={{ marginTop: 36 }} data-stagger>
                {Object.entries(PLANS).map(([key, p]) => (
                  <article className={`mkPlan${key === 'free' ? ' current' : ''}`} key={key} data-stagger-item>
                    <div className="head">
                      {key === 'free' ? <span className="now">Your plan</span> : null}
                      <h3>{p.name}</h3>
                    </div>
                    <div className="body">
                      <div className="price">
                        <span>{p.price.split('/')[0]}</span>
                        {p.price.includes('/')
                          ? <span className="per">/{p.price.split('/')[1]}</span> : null}
                      </div>
                      <div className="mins">{p.minutes.toLocaleString()} conversation minutes a month</div>
                      <p className="inc">{p.includes}</p>
                      {key === 'free'
                        ? <Link href="/signup" className="mkBtn">Start free</Link>
                        : <button className="mkBtn" disabled>Coming at launch</button>}
                    </div>
                  </article>
                ))}
              </div>
              <div className="mkLater mkReveal">
                <strong style={{ color: 'var(--mk-fg)' }}>Teams</strong>
                <span>— later. Shared billing and per-seat minutes are not built yet.</span>
              </div>
              <p className="mkNote mkReveal">
                Prices are provisional: the PRD sets them and requires real cost
                per conversation minute to be calculated before launch.
              </p>

              <div className="mkReveal" style={{ marginTop: 72 }}>
                <h2 className="mkTitle">Put it on the next call.</h2>
                <p className="mkLead">Windows 10 and 11. Roughly 1.4 GB once the models are downloaded.</p>
                <div style={{ display: 'flex', gap: 12, marginTop: 24, flexWrap: 'wrap' }}>
                  <Magnetic as={Link} href="/download" className="mkBtn lg">
                    <Download size={17} /> Download for Windows
                  </Magnetic>
                  <button className="mkBtn ghost lg" disabled>macOS — coming</button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <Footer />
    </div>
  );
}
