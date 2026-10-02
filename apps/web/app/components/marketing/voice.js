'use client';

import { useCallback, useEffect, useState } from 'react';

/**
 * Echo's voice, and the browser's permission to use it.
 *
 * Browsers will not speak before the page has been touched, so nothing here
 * tries: speech is off until someone presses "Hear Echo", and that choice is
 * remembered for the visit. Every call is a no-op when it is off or when the
 * device has no English voice, so a caller never has to check first and the
 * page never half-works.
 */
const KEY = 'echo.voice';
const EVENT = 'echo:voice';

export function speechSupported() {
  return typeof window !== 'undefined'
    && 'speechSynthesis' in window
    && typeof window.SpeechSynthesisUtterance === 'function';
}

/** The best English voice this device has, or null. */
export function englishVoice() {
  if (!speechSupported()) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  const en = voices.filter((v) => /^en(-|_|$)/i.test(v.lang));
  if (!en.length) return null;
  // A natural-sounding one if the device has it, otherwise whatever English is.
  const nice = en.find((v) => /natural|neural|premium|enhanced/i.test(v.name));
  return nice
    || en.find((v) => /^en-GB/i.test(v.lang))
    || en.find((v) => /^en-US/i.test(v.lang))
    || en[0];
}

export function isVoiceOn() {
  if (typeof window === 'undefined') return false;
  try {
    return window.localStorage.getItem(KEY) === 'on';
  } catch {
    return false;                       // private windows, blocked storage
  }
}

export function setVoiceOn(on) {
  try {
    window.localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
    /* the toggle still works for this page, it just will not be remembered */
  }
  if (!on) cancelSpeech();
  window.dispatchEvent(new CustomEvent(EVENT, { detail: on }));
}

export function cancelSpeech() {
  if (speechSupported()) window.speechSynthesis.cancel();
}

/**
 * Say something, if speech is on and possible.
 * `onEnd` fires whether it spoke, failed, or was never going to.
 */
export function speak(text, { interrupt = true, onStart, onEnd } = {}) {
  if (!text || !isVoiceOn() || !speechSupported()) { onEnd?.(); return false; }
  const voice = englishVoice();
  if (!voice) { onEnd?.(); return false; }
  if (interrupt) window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voice;
  u.lang = voice.lang;
  u.rate = 1.02;
  u.onstart = () => onStart?.();
  u.onend = () => onEnd?.();
  u.onerror = () => onEnd?.();
  window.speechSynthesis.speak(u);
  return true;
}

/** [on, setOn, available] - available is false until a voice actually exists. */
export function useVoice() {
  const [on, setOn] = useState(false);
  const [available, setAvailable] = useState(false);

  useEffect(() => {
    if (!speechSupported()) return;
    const check = () => setAvailable(!!englishVoice());
    check();
    setOn(isVoiceOn());
    window.speechSynthesis.addEventListener('voiceschanged', check);
    const onEvt = (e) => setOn(!!e.detail);
    window.addEventListener(EVENT, onEvt);
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', check);
      window.removeEventListener(EVENT, onEvt);
      cancelSpeech();
    };
  }, []);

  const toggle = useCallback((next) => {
    const v = next === undefined ? !isVoiceOn() : !!next;
    setVoiceOn(v);
    setOn(v);
  }, []);

  return [on, toggle, available];
}

/* ---------------------------------------------------------------- listening */

export function recognitionSupported() {
  return typeof window !== 'undefined'
    && !!(window.SpeechRecognition || window.webkitSpeechRecognition);
}

/** Start one dictation. Returns a stop() function, or null if unsupported. */
export function listenOnce({ onResult, onEnd }) {
  const Rec = typeof window !== 'undefined'
    && (window.SpeechRecognition || window.webkitSpeechRecognition);
  if (!Rec) return null;
  const rec = new Rec();
  rec.lang = 'en-US';
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  rec.onresult = (e) => {
    const text = Array.from(e.results).map((r) => r[0].transcript).join('');
    onResult?.(text, e.results[e.results.length - 1].isFinal);
  };
  rec.onend = () => onEnd?.();
  rec.onerror = () => onEnd?.();
  try {
    rec.start();
  } catch {
    onEnd?.();
    return null;
  }
  return () => { try { rec.stop(); } catch { /* already stopped */ } };
}
