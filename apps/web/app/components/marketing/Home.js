'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Cpu, MessagesSquare, EyeOff, Download, ArrowRight, Check, Minus } from 'lucide-react';
import { Footer, Magnetic, Nav, reduced } from './Chrome';
import CallWindow from './CallWindow';
import MorphWord from './MorphWord';
import Pipeline from './Pipeline';
import Ribbon from './Ribbon';
import Laptop from './Laptop';
import LastCaption from './LastCaption';
import AskEcho from './AskEcho';
import TryALine from './TryALine';
import { InstallScene, TheySpeakScene, AnswerScene, UseCases } from './Scenes';
import EndOfCall from './EndOfCall';
import { PLANS } from '../../../lib/plans';

/* The page is one call, and these are its timecodes. Every section is a moment
   in that call rather than a feature block, so the eyebrow is the clock. */
/* Which elements tilt, and how far at the very corner. */
/* Echo narrates the pipeline diagram. False removes him and the bubble,
   and the track re-centres with no gap. */
const SHOW_ECHO_NARRATOR = true;

/* The caption pair that fades above the footer. */
const SHOW_LAST_CAPTION = true;

/* The whole "Inside one sentence" section. False removes it; the section owns
   its own vertical padding, so nothing is left behind. */
const SHOW_WORKFLOW = true;


const CARDS = '.mkFlat, .mkPlan, .mkCase .mkTile';
const TILT = 6;

const MOMENTS = [
  { tc: '00:00', what: 'Install' },
  { tc: '00:14', what: 'They speak' },
  { tc: '01:02', what: 'You answer' },
  { tc: '02:30', what: 'On your machine' },
  { tc: '03:45', what: 'End of call' },
];

/* Kept in step with LANGUAGE_ROWS in lib/content.js, which the languages page
   and Echo both read. Two states only: a pair is available once it has been run
   end to end in both directions and checked against a recording, or it is not
   yet. What a pair scored belongs in bench/, not on the home page. */
const LANGS = [
  ['French ⇄ English', 'Verified · two-way', 'ok'],
  ['Spanish ⇄ English', 'Verified · two-way', 'ok'],
  ['German ⇄ English', 'Verified · two-way', 'ok'],
  ['Portuguese ⇄ English', 'Verified · two-way', 'ok'],
  ['Arabic ⇄ English', 'Coming soon', ''],
  ['Hindi ⇄ English', 'Coming soon', ''],
  ['Urdu ⇄ English', 'Coming soon', ''],
  ['Chinese ⇄ English', 'Coming soon', ''],
]

/* A moment is copy on the left and the thing it is describing on the right.
   It used to stack them, which left the right half of every one of these
   sections empty and the scene smaller than the paragraph above it. */
function Moment({ i, id, title, lead, scene, children }) {
  const m = MOMENTS[i];
  return (
    <section className="mkSection" data-moment={i} id={id}>
      <div className="mkWrap">
        <div className="mkMomentGrid">
          <div className="mkMomentCopy">
            {/* The timecode is the eyebrow now, which is the only place it was
                ever read anyway. */}
            <p className="mkEyebrow mkReveal"><span className="tc">{m.tc}</span> · {m.what}</p>
            <h2 className="mkTitle mkReveal">{title}</h2>
            {lead ? <p className="mkLead mkReveal">{lead}</p> : null}
            {children}
          </div>
          <div className="mkMomentScene mkReveal">{scene}</div>
        </div>
      </div>
    </section>
  );
}

export default function Home() {
  const stageRef = useRef(null);
  const topFillRef = useRef(null);
  const boothPinRef = useRef(null);
  const laneLRef = useRef(null);
  const laneRRef = useRef(null);
  const [stuck, setStuck] = useState(false);

  // The nav is flat on the paper until the page moves under it.
  useEffect(() => {
    const onScroll = () => setStuck(window.scrollY > 40);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  /* Reveals, and the icon draw, driven by what is actually on screen.
   *
   * Not a ScrollTrigger: those measure a start and an end once, and the nine
   * photographs on this page change the layout after that measurement, so
   * sections below the fold were left sitting at opacity 0.34 forever. An
   * IntersectionObserver has nothing cached - it reports what the browser can
   * see right now - and it sets a class, so "revealed" is exactly opacity 1
   * rather than wherever a tween happened to stop.
   */
  useEffect(() => {
    const items = Array.from(document.querySelectorAll('.mkReveal, [data-stagger-item]'));
    if (!items.length) return;

    // Stamp each stagger group's index for the CSS delay.
    document.querySelectorAll('[data-stagger]').forEach((g) => {
      g.querySelectorAll('[data-stagger-item]').forEach((el, n) => {
        el.style.setProperty('--i', String(n));
      });
    });
    // Two things per shape, and they do different jobs: pathLength normalises
    // every geometry to a dash length of 100 (getTotalLength() is not defined
    // for rect, circle or line), and the class is what the CSS selects on.
    // Selecting on [pathLength] did not work: Chrome reported the rule as
    // matching while applying none of it. A class is not ambiguous.
    document.querySelectorAll('.mkFlat svg').forEach((svg) => {
      svg.querySelectorAll('path, circle, rect, line, polyline, polygon')
         .forEach((el) => {
           el.setAttribute('pathLength', '100');
           el.classList.add('mkStroke');
         });
    });

    if (reduced()) { items.forEach((el) => el.classList.add('in')); return; }

    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.01 });
    items.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  /* Lenis, and everything on this page that is tied to the scroll position.
   *
   * This block was lost when the reveals were moved to an IntersectionObserver:
   * the reveal tweens and the whole GSAP setup went together, which also took
   * the hero stage travel, the rail, the playhead and the booth lanes with it.
   * The reveals stay on the observer - they are better there - and everything
   * that genuinely needs a scrub comes back.
   */
  useEffect(() => {
    if (reduced()) return;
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
      // Exposed outside production so a scroll-driven animation can be measured
      // deterministically. window.scrollTo does not work while Lenis is running:
      // it owns the scroll position and writes its own value back on the next
      // frame, which made three capture runs disagree with each other.
      if (process.env.NODE_ENV !== 'production') window.__lenis = lenis;
      lenis.on('scroll', ScrollTrigger.update);
      const loop = (t) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
      raf = requestAnimationFrame(loop);

      ctx = gsap.context(() => {
        // The stage travels to the centre of the content column as it flattens,
        // and arrives as the window the first moment of the call is looking at.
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
          // Flat on the paper, it should not still be throwing one. This is
          // .mkVideoWin rather than .mkCall: the call-window rebuild replaced
          // that element, and .mkCall is no longer in the markup at all.
          const win = stage.querySelector('.mkVideoWin');
          if (win) {
            gsap.to(win, {
              boxShadow: '6px 10px 30px -24px rgba(19, 45, 80, .5)',
              ease: 'power2.out',
              scrollTrigger: {
                trigger: '.mkHero', start: 'top top',
                endTrigger: '[data-moment="0"]', end: 'top top', scrub: 0.6,
              },
            });
          }
        });

        // The progress line across the top of the viewport. It is the whole of
        // "where am I" now - the rail that used to do this job is gone.
        ScrollTrigger.create({
          trigger: 'body', start: 'top top', end: 'bottom bottom', scrub: true,
          onUpdate: (self) => {
            const p = Math.max(0, Math.min(1, self.progress));
            if (topFillRef.current) topFillRef.current.style.width = `${p * 100}%`;
          },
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

  /* The two lanes meet as the section arrives.
   *
   * This used to be a pinned GSAP timeline: the page stopped for 1400px of
   * scroll while the lanes travelled. That pin was most of the page's dead
   * space, and scroll-jacking to move two cards 26% was never a fair trade.
   */
  useEffect(() => {
    const el = boothPinRef.current;
    if (!el) return;
    if (reduced()) { el.classList.add('in'); return; }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { el.classList.add('in'); io.unobserve(el); }
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0.2 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  /* Cards light their border where the cursor is.
   *
   * The first version listened on the document and called
   * getBoundingClientRect() inside a rAF on every single pointermove, then
   * wrote a custom property. A trace put FunctionCall at 2530ms and
   * UpdateLayoutTree at 1289ms over an 8s scroll, and this was a large part of
   * both: reading a rect forces layout, and writing a custom property
   * invalidates style for the subtree - on every move, over the whole page.
   *
   * Now the rect is measured ONCE when the pointer enters a card and reused
   * until it leaves, and nothing runs at all while the pointer is between
   * cards.
   */
  useEffect(() => {
    if (reduced()) return;
    let card = null, rect = null, raf = 0, x = 0, y = 0;

    const paint = () => {
      raf = 0;
      if (!card || !rect) return;
      card.style.setProperty('--mx', `${x - rect.left}px`);
      card.style.setProperty('--my', `${y - rect.top}px`);
      // -1..1 from the card's centre, clamped so a pointer that leaves the
      // card between two frames cannot throw the tilt past its limit.
      const dx = Math.max(-1, Math.min(1, (x - (rect.left + rect.width / 2)) / (rect.width / 2)));
      const dy = Math.max(-1, Math.min(1, (y - (rect.top + rect.height / 2)) / (rect.height / 2)));
      card.style.setProperty('--ry', `${dx * TILT}deg`);
      card.style.setProperty('--rx', `${-dy * TILT}deg`);
    };
    const release = (el) => {
      if (!el) return;
      el.classList.remove('mkTilting');         // back to the slow ease
      el.style.removeProperty('--rx');
      el.style.removeProperty('--ry');
    };
    const onOver = (e) => {
      const el = e.target instanceof Element ? e.target.closest(CARDS) : null;
      if (el === card) return;
      release(card);
      card = el;
      rect = el ? el.getBoundingClientRect() : null;
      if (el) el.classList.add('mkTilting');
    };
    const onMove = (e) => {
      if (!card) return;
      x = e.clientX; y = e.clientY;
      if (!raf) raf = requestAnimationFrame(paint);
    };

    // pointerover alone never fires when the pointer leaves the last card for
    // open page, so a card could be left holding its tilt.
    const onOut = (e) => {
      if (card && e.target instanceof Element && e.target.closest(CARDS) === card
          && !(e.relatedTarget instanceof Element && card.contains(e.relatedTarget))) {
        release(card);
        card = null;
        rect = null;
      }
    };
    document.addEventListener('pointerover', onOver, { passive: true });
    document.addEventListener('pointermove', onMove, { passive: true });
    document.addEventListener('pointerout', onOut, { passive: true });
    return () => {
      cancelAnimationFrame(raf);
      release(card);
      document.removeEventListener('pointerover', onOver);
      document.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerout', onOut);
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

      <TryALine />

      {SHOW_WORKFLOW ? <Pipeline showEchoNarrator={SHOW_ECHO_NARRATOR} /> : null}
      <AskEcho />


      {/* 00:00 ------------------------------------------------- INSTALL */}
      <Moment i={0} id="how"
        scene={<InstallScene />}
        title="One installer, then it is just there."
        lead="It sets up the virtual microphone your call app reads as an input and downloads the models once. No keys to paste, no drivers to choose, and nothing to configure before the first call.">
        <div className="mkReveal" style={{ marginTop: 28, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          {['Zoom', 'Meet', 'Teams', 'A phone on speaker'].map((s) => (
            <span key={s} className="mkTag">{s}</span>
          ))}
        </div>
      </Moment>

      {/* 00:14 --------------------------------------------- THEY SPEAK */}
      <Moment i={1}
        scene={<TheySpeakScene />}
        title="They speak. You read it."
        lead="Their sentence arrives as a caption in your language a couple of seconds after they finish it — and is read aloud to you if you want it to be.">
        <Ribbon direction="incoming" />
      </Moment>

      {/* 01:02 ------------------------------------ YOU ANSWER (pinned) */}
      <section className="mkSection" data-moment={2} style={{ paddingBottom: 0 }}>
        <div className="mkWrap">
          <div className="mkMomentGrid">
            <div className="mkMomentCopy">
              <p className="mkEyebrow mkReveal"><span className="tc">01:02</span> · You answer</p>
              <h2 className="mkTitle mkReveal">They hear you in their language. You read them in yours.</h2>
              <p className="mkLead mkReveal">
                One call, two lanes. What you say is spoken into the virtual
                microphone their call app is already listening to.
              </p>
              {/* The outgoing figures belong here: they time your sentence
                  reaching the far end, not theirs reaching you. */}
              <Ribbon direction="outgoing" />
            </div>
            <div className="mkMomentScene mkReveal"><AnswerScene /></div>
          </div>
        </div>
      </section>
      <div className="mkBoothPin" ref={boothPinRef}>
        <div className="mkWrap mkBooth">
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
          <h2 className="mkTitle mkReveal">The same call, in three places.</h2>
          <p className="mkLead mkReveal">Illustrative examples.</p>
          <div className="mkReveal mkCasesRow"><UseCases /></div>
        </div>
      </section>

      {/* ------------------------------------------------ WHY DIFFERENT */}
      <section className="mkSection">
        <div className="mkWrap">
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
      </section>

      {/* 02:30 -------------------------------------------------- PRIVACY */}
      {/* Full-bleed navy: the one place the page goes dark, because this is the
          one claim that is about the machine rather than the call. */}
      <section className="mkSection mkBand" data-moment={3} id="privacy">
        <div className="mkWrap">
          <div className="mkPrivacy">
              <div className="mkReveal mkBandLeft"><Laptop /></div>
              <div>
                <p className="mkEyebrow mkReveal"><span className="tc">02:30</span> On your machine</p>
                <h2 className="mkTitle mkReveal">Your machine is where it all happens.</h2>
                <div className="mkKV mkReveal">
                  <div><Check size={18} className="y" /><span>Stored here: models, settings, and a usage record.</span></div>
                  <div><Check size={18} className="y" /><span>Sent to us: session length, language pair, device name.</span></div>
                  <div><Minus size={18} className="n" /><span>Never sent: audio, microphone, or any text of the call.</span></div>
                  <div><Minus size={18} className="n" /><span>Transcripts are not stored by default.</span></div>
                </div>
              </div>
            </div>
          </div>
      </section>

      {/* ------------------------------------------------------ LANGUAGES */}
      <section className="mkSection" id="languages">
        <div className="mkWrap">
          <div>
              <h2 className="mkTitle mkReveal">Only what has been measured.</h2>
              <p className="mkLead mkReveal">
                Four pairs are live, both ways. A language appears here only after it has been run
                end to end and checked against a recording of the call — not because a model claims it.
              </p>
              <table className="mkLangs mkReveal" style={{ marginTop: 32 }}>
                <thead><tr><th>Pair</th><th>Status</th></tr></thead>
                <tbody>
                  {LANGS.map(([pair, status, cls]) => (
                    <tr key={pair}>
                      <td>{pair}</td>
                      <td><span className={`mkTag ${cls}`}>{status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
      </section>

      {/* 03:45 ------------------------------------- END OF CALL / PRICING */}
      <section className="mkSection" data-moment={4}>
        <div className="mkWrap">
          <div>
              <p className="mkEyebrow mkReveal"><span className="tc">03:45</span> End of call</p>
              <h2 className="mkTitle mkReveal">When the call ends, it&rsquo;s saved. What was said is not.</h2>
              <p className="mkLead mkReveal">
                The session is written down as a length and a language pair. The
                words themselves are never stored, here or anywhere.
              </p>
              <EndOfCall />

              {/* Pricing lives inside the closing section rather than owning
                  one; the nav still needs somewhere to point. */}
              <span id="pricing" className="mkAnchor" aria-hidden="true" />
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
      </section>

      {SHOW_LAST_CAPTION ? (
        <div className="mkWrap"><LastCaption /></div>
      ) : null}
      <Footer />
    </div>
  );
}
