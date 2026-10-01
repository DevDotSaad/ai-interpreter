'use client';

import Image from 'next/image';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Mic, MicOff, Volume2 } from 'lucide-react';
import { reduced } from './Chrome';

/**
 * TRY A LINE - the one interactive thing on the page that is not a mock.
 *
 * It replaced a play button that could not be pressed. The rules it works under:
 *
 *  - The six French lines are written here, once, and reviewed. Nothing is
 *    translated in the browser, because there is no translator in the browser;
 *    a site that invented French on the fly would be lying about the product's
 *    one job.
 *  - Free text is therefore NOT translated. It types into YOU and says so.
 *    There is no circumstance in which this component shows a translation it
 *    did not already have.
 *  - The voice is the browser's own speechSynthesis, which is not the product's
 *    Piper voice. It is labelled a preview for that reason, and if the device
 *    has no French voice it says so rather than reading French in an English
 *    accent.
 */
const PAIRS = [
  ['Could we move the delivery date to the end of the month?',
   'Pourrions-nous reporter la date de livraison à la fin du mois ?'],
  ['The pricing works for us, but the timeline is tight.',
   'Le prix nous convient, mais le calendrier est serré.'],
  ['I will send the revised schedule this afternoon.',
   'Je vous enverrai le calendrier révisé cet après-midi.'],
  ['Can you share the order number?',
   'Pouvez-vous me communiquer le numéro de commande ?'],
  ['We are happy to proceed once the schedule is agreed.',
   'Nous sommes prêts à avancer dès que le calendrier sera validé.'],
  ['Thanks for making the time today.',
   "Merci d'avoir pris le temps aujourd'hui."],
];

const WAVE = [4, 9, 14, 7, 12, 5, 10, 6, 11, 8];
const MAX_FREE = 80;

function frenchVoice() {
  if (typeof window === 'undefined' || !window.speechSynthesis) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  return voices.find((v) => /^fr(-|_|$)/i.test(v.lang)) || null;
}

export default function TryALine() {
  const [typed, setTyped] = useState('');
  const [card, setCard] = useState(null);      // {fr} | {note} | null
  const [speaking, setSpeaking] = useState(false);
  const [free, setFree] = useState('');
  const [voiceNote, setVoiceNote] = useState('');
  const [hasVoices, setHasVoices] = useState(false);
  const run = useRef(0);

  // Voices arrive asynchronously in every browser that has them.
  useEffect(() => {
    if (typeof window === 'undefined' || !window.speechSynthesis) return;
    const check = () => setHasVoices(!!frenchVoice());
    check();
    window.speechSynthesis.addEventListener('voiceschanged', check);
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', check);
      window.speechSynthesis.cancel();
    };
  }, []);

  const play = useCallback(async (en, fr) => {
    const me = ++run.current;
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setCard(null);
    setSpeaking(false);
    setVoiceNote('');
    setTyped('');

    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    if (reduced()) {
      setTyped(en);
    } else {
      for (let c = 1; c <= en.length; c += 2) {
        if (run.current !== me) return;
        setTyped(en.slice(0, c));
        await wait(16);
      }
      setTyped(en);
      await wait(260);
    }
    if (run.current !== me) return;

    if (!fr) {
      // Free text. We have no translator here and will not pretend otherwise.
      setCard({ note: 'Install the app to translate your own lines.' });
      return;
    }

    setCard({ fr });
    const voice = frenchVoice();
    if (!voice) {
      setVoiceNote('Voice preview needs a French voice on this device.');
      return;
    }
    const u = new SpeechSynthesisUtterance(fr);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = 1;
    u.onstart = () => { if (run.current === me) setSpeaking(true); };
    u.onend = () => { if (run.current === me) setSpeaking(false); };
    u.onerror = () => {
      if (run.current !== me) return;
      setSpeaking(false);
      setVoiceNote('This browser would not play the voice preview.');
    };
    window.speechSynthesis.speak(u);
  }, []);

  const submitFree = (e) => {
    e.preventDefault();
    const text = free.trim().slice(0, MAX_FREE);
    if (text) play(text, null);
  };

  return (
    <section className="mkSection tight mkTrySection" id="try">
      <div className="mkWrap">
        <p className="mkEyebrow mkReveal">Try a line</p>
        <h2 className="mkTitle mkReveal">Say something, and hear it in French.</h2>

        <div className="mkTry mkReveal">
          <div className="mkDemoFrame">
            {/* left: the person on the call */}
            <div className="mkTryTile">
              <Image src="/people/they-speak.webp" alt="" width={480} height={360}
                     sizes="(max-width: 860px) 90vw, 440px" loading="lazy" />
              <span className="nm">
                {speaking ? <Mic size={11} strokeWidth={2.4} /> : <MicOff size={11} strokeWidth={2.4} />}
                Claire · Paris
              </span>
            </div>

            {/* right: the product's own overlay */}
            <div className="mkTryOverlay">
              <div className="mkStrip">
                <span className="mkDot" />
                <span className="mkState">{speaking ? 'Speaking' : 'Listening'}</span>
                <span className="mkPair">EN → FR</span>
              </div>

              <div className="mkTryYou">
                <span className="who">YOU</span>
                <p className="mkTyping">
                  <b>{typed}</b>
                  {!reduced() && typed && !card ? <span className="mkCaret" /> : null}
                </p>
              </div>

              <div className="mkTrySlot">
                {card?.fr ? (
                  <div className="mkCard mkTryCard">
                    <div className="tr">{card.fr}</div>
                    <div className="or">What the far end hears, spoken aloud.</div>
                  </div>
                ) : card?.note ? (
                  <div className="mkCard mkTryCard note">
                    <div className="tr">{card.note}</div>
                  </div>
                ) : (
                  <p className="mkTryHint">Pick a line below.</p>
                )}
              </div>

              <div className="mkSpokenRow">
                <div className={`mkWave${speaking ? ' on' : ''}`} aria-hidden="true">
                  {WAVE.map((h, n) => <i key={n} style={{ height: speaking ? h + 4 : 4 }} />)}
                </div>
                {speaking ? <span className="mkSpoken"><Volume2 size={12} /> spoken</span> : null}
              </div>
            </div>
          </div>

          <div className="mkTryPicks">
            {PAIRS.map(([en, fr]) => (
              <button key={en} type="button" className="mkChipBtn"
                      onClick={() => play(en, fr)}>
                {en}
              </button>
            ))}
          </div>

          <form className="mkTryFree" onSubmit={submitFree}>
            <input value={free} maxLength={MAX_FREE}
                   onChange={(e) => setFree(e.target.value)}
                   placeholder="…or type your own line (not translated here)"
                   aria-label="Type your own line" />
            <span className="count">{free.length}/{MAX_FREE}</span>
            <button type="submit" className="mkBtn ghost">Type it</button>
          </form>

          <p className="mkDemoNote">
            Interactive preview. The app does this live, on your machine, for
            anything you say.
            {voiceNote ? <strong className="warn"> {voiceNote}</strong> : null}
            {!hasVoices && !voiceNote
              ? <span className="warn"> No French voice found on this device — the card still shows.</span>
              : null}
          </p>
        </div>
      </div>
    </section>
  );
}
