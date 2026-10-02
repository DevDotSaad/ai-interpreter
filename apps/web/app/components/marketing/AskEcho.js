'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUp, Mic, Square, Volume2, VolumeX, X } from 'lucide-react';
import Echo from './Echo';
import { reduced } from './Chrome';
import { cancelSpeech, listenOnce, recognitionSupported, speak, useVoice } from './voice';

/**
 * ASK ECHO - the character, wired to the site's own content.
 *
 * Everything it says comes from /api/ask, which answers only from the pages and
 * says "I don't know yet" otherwise. When there is no key the panel says Echo is
 * offline. It never shows an answer that did not come down the wire: there is no
 * canned reply anywhere in this file.
 */
export const SUGGESTIONS = [
  'Does it work on Teams?',
  'What leaves my computer?',
  'Which languages are verified?',
  'What does it cost?',
];

/** Other parts of the page open the panel by asking for a question. */
export function askEcho(question) {
  window.dispatchEvent(new CustomEvent('echo:ask', { detail: question || '' }));
}

export default function AskEcho() {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState('');
  const [answer, setAnswer] = useState('');
  const [state, setState] = useState('idle');     // idle | thinking | streaming | error
  const [error, setError] = useState('');
  const inputRef = useRef(null);
  const bodyRef = useRef(null);
  const abort = useRef(null);
  const stopListening = useRef(null);
  const [listening, setListening] = useState(false);
  const [voiceOn, toggleVoice, voiceAvailable] = useVoice();

  const ask = useCallback(async (question) => {
    const text = (question || '').trim();
    if (!text) return;
    abort.current?.abort();
    const ctl = new AbortController();
    abort.current = ctl;

    setQ(text);
    setAnswer('');
    setError('');
    setState('thinking');

    try {
      const res = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ question: text }),
        signal: ctl.signal,
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        setError(data.error === 'offline'
          ? 'Echo is offline.'
          : (data.message || 'Echo could not answer just now.'));
        setState('error');
        return;
      }

      setState('streaming');
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        setAnswer((a) => a + decoder.decode(value, { stream: true }));
      }
      setState('idle');
      // Spoken only once it is complete: reading a half-arrived sentence aloud
      // and then correcting it is worse than waiting.
      setAnswer((a) => { speak(a); return a; });
    } catch (e) {
      if (e.name === 'AbortError') return;
      setError('Echo could not be reached.');
      setState('error');
    }
  }, []);

  /* "/" opens it, the way a search box does - but never while someone is
     typing somewhere else, or the key would vanish out of their sentence.
     Nothing else opens this panel: it has no autofocus and no timer, and the
     only other way in is the floating button or an explicit askEcho() call. */
  useEffect(() => {
    const onSlash = (e) => {
      if (e.key !== '/' || e.metaKey || e.ctrlKey || e.altKey) return;
      const t = e.target;
      const typing = t instanceof Element
        && (t.closest('input, textarea, select') || t.isContentEditable);
      if (typing) return;
      e.preventDefault();
      setOpen(true);
    };
    window.addEventListener('keydown', onSlash);
    return () => window.removeEventListener('keydown', onSlash);
  }, []);

  // The home-page section and anything else can open this with a question.
  useEffect(() => {
    const onAsk = (e) => {
      setOpen(true);
      if (e.detail) ask(e.detail);
    };
    window.addEventListener('echo:ask', onAsk);
    return () => window.removeEventListener('echo:ask', onAsk);
  }, [ask]);

  useEffect(() => {
    if (!open) {
      abort.current?.abort();
      cancelSpeech();
      stopListening.current?.();
      return;
    }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false); };
    window.addEventListener('keydown', onKey);
    const t = setTimeout(() => inputRef.current?.focus(), 120);
    return () => { window.removeEventListener('keydown', onKey); clearTimeout(t); };
  }, [open]);

  // Follow the answer as it arrives.
  useEffect(() => {
    const el = bodyRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [answer, state]);

  const dictate = () => {
    if (listening) { stopListening.current?.(); return; }
    const stop = listenOnce({
      onResult: (text, final) => {
        if (inputRef.current) inputRef.current.value = text;
        if (final) { stopListening.current?.(); ask(text); }
      },
      onEnd: () => { setListening(false); stopListening.current = null; },
    });
    if (stop) { stopListening.current = stop; setListening(true); }
  };

  const echoState = state === 'streaming' ? 'speaking'
    : state === 'thinking' ? 'listening' : 'idle';

  return (
    <>
      <button type="button" className={`mkAskBtn${open ? ' hidden' : ''}`}
              onClick={() => setOpen(true)} aria-label="Ask Echo about the product">
        <span className="head"><Echo state="listening" size={38} still /></span>
        <span className="lbl">Ask Echo</span>
      </button>

      {open ? (
        <div className="mkAskPanel" role="dialog" aria-label="Ask Echo">
          <header>
            <Echo state={echoState} size={48} />
            <div className="t">
              <strong>Echo</strong>
              <span>
                {state === 'thinking' ? 'thinking…'
                  : state === 'streaming' ? 'answering…'
                  : 'answers from this site only'}
              </span>
            </div>
            {voiceAvailable ? (
              <button type="button" className={voiceOn ? 'v on' : 'v'}
                      onClick={() => { if (voiceOn) cancelSpeech(); toggleVoice(); }}
                      aria-pressed={voiceOn}
                      aria-label={voiceOn ? 'Turn Echo’s voice off' : 'Turn Echo’s voice on'}>
                {voiceOn ? <Volume2 size={16} /> : <VolumeX size={16} />}
              </button>
            ) : null}
            <button type="button" onClick={() => setOpen(false)} aria-label="Close">
              <X size={18} />
            </button>
          </header>

          <div className="body" ref={bodyRef}>
            {q ? <p className="q">{q}</p> : null}

            {error ? (
              <p className="err">{error}</p>
            ) : answer ? (
              <p className="a">{answer}{state === 'streaming' ? <span className="mkCaret" /> : null}</p>
            ) : state === 'thinking' ? (
              <p className="a muted">…</p>
            ) : (
              <>
                <p className="muted">
                  Ask about how it works, what leaves your computer, which
                  languages are verified, or what it costs.
                </p>
                <div className="sugs">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} type="button" onClick={() => ask(s)}>{s}</button>
                  ))}
                </div>
              </>
            )}
          </div>

          <form onSubmit={(e) => { e.preventDefault(); const v = inputRef.current.value; inputRef.current.value = ''; ask(v); }}>
            <input ref={inputRef} placeholder="Ask Echo…" aria-label="Ask Echo a question"
                   maxLength={400} />
            {recognitionSupported() ? (
              <button type="button" className={listening ? 'mic on' : 'mic'} onClick={dictate}
                      aria-label={listening ? 'Stop listening' : 'Ask by voice'}>
                {listening ? <Square size={14} /> : <Mic size={16} />}
              </button>
            ) : null}
            <button type="submit" aria-label="Send"><ArrowUp size={16} /></button>
          </form>
        </div>
      ) : null}
    </>
  );
}
