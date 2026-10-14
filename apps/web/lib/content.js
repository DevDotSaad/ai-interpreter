/**
 * The site's own words, in one place.
 *
 * The pages render this and Echo answers from it. That is the point: Echo is
 * told to answer only from the content of the site, and this is the file that
 * makes "the content of the site" a thing a program can hold rather than a
 * claim about some pages. If a page and Echo ever disagree, it is because
 * something stopped importing from here.
 */
import { PLANS } from './plans';

export const STEPS = [
  ['Install it',
   'One installer for Windows. It sets up the virtual microphone your call app reads as an input, and downloads the speech, translation and voice models once. Nothing is fetched again after that.'],
  ['Pick the two languages',
   'Whose language you are reading, and which one you want to be heard in. The overlay remembers the pair.'],
  ['Take the call',
   'Zoom, Meet, Teams, or a phone on speaker. The app listens to the call audio on your machine — it does not join the meeting, and the other side sees no extra participant.'],
  ['Read the next line',
   'What they say arrives as a caption in your language a couple of seconds after they say it, and it is read aloud to you if you want.'],
  ['Be heard',
   'What you say is translated and spoken into the virtual microphone. In the call app you select that microphone instead of your own, and the far end simply hears you in their language.'],
];

export const NOT_DOES = [
  'It does not join your meeting as a bot or a participant.',
  'It does not record the call or keep a transcript unless you ask it to.',
  'It does not translate a language pair that has not been measured — see the languages page.',
];

export const PRIVACY = {
  lead: 'Speech recognition, translation and the synthesised voice all run on your computer. That is an architectural decision, recorded in ADR 0003, not a setting you have to find.',
  stored: [
    'The speech, translation and voice models, downloaded once.',
    'Your settings: languages, direction, and the names you want kept intact.',
    'A usage record per session — when it started, how long it ran, which languages.',
  ],
  sent: [
    'The length of each session, the language pair, and a device name.',
    'That is what counts your conversation minutes. It is the whole payload.',
  ],
  never: [
    'Your call audio, and your microphone.',
    'The text of anything said on the call, in either language.',
    'Transcripts are not stored by default — not locally, and not by us.',
  ],
  offline: 'If a session cannot reach the server, the usage record waits on your computer and is sent the next time you are online. It never contains anything but the numbers above.',
};

export const QA = [
  ['Does it join my meeting?',
   'No. It listens to the call audio already playing on your computer, and speaks into a virtual microphone you select in the call app. Nobody sees an extra participant.'],
  ['Can the other side tell?',
   'They hear a synthesised voice speaking their language. Nothing announces the app, and the overlay you read is excluded from screen-share.'],
  ['Does my audio go to a server?',
   'No. Speech recognition, translation and the voice all run on your machine. What we receive is the length of each session, the language pair and a device name, so your minutes can be counted.'],
  ['How fast is it?',
   'On the machine it was built and measured on, the far end hears the translation about three seconds after the sentence ends. Most of that is transcription.'],
  ['Which languages actually work?',
   'Four languages work in both directions today: French, Spanish, German and Portuguese, each paired with English. Everything else is listed as coming soon on the languages page. A pair only becomes verified after it has been run end to end and checked against a recording of the call.'],
  ['What do I need?',
   'Windows 10 or 11, and roughly 1.4 GB of disk once the models are downloaded. It runs on four CPU cores; more cores means lower latency.'],
  ['Is there a macOS version?',
   'Not yet. The audio plumbing it depends on is Windows-specific and macOS is a separate piece of work.'],
  ['Are transcripts saved?',
   'Not by default, anywhere. If that changes it will be something you turn on, not something you discover.'],
];

/* A pair is "available" only once it has been run end to end, in both
   directions, twice, and scored on a recording of the call path. Everything
   else says "coming soon" and nothing more - what it scored, and why it did not
   pass, is engineering detail that belongs in bench/, not on a public page. */
export const LANGUAGE_ROWS = [
  ['French ⇄ English', 'Verified · two-way', 'ok'],
  ['Spanish ⇄ English', 'Verified · two-way', 'ok'],
  ['German ⇄ English', 'Verified · two-way', 'ok'],
  ['Portuguese ⇄ English', 'Verified · two-way', 'ok'],
  ['Arabic ⇄ English', 'Coming soon', ''],
  ['Hindi ⇄ English', 'Coming soon', ''],
  ['Urdu ⇄ English', 'Coming soon', ''],
  ['Chinese ⇄ English', 'Coming soon', ''],
];

export const LANGUAGE_CAVEAT =
  'Machine accuracy is not a native-speaker check. The testing behind this is transcribers scoring transcribers: no native speaker has reviewed the output for any language here, and the non-English test sentences were written by a machine too.';

export const REQUIREMENTS = 'Windows 10 and 11. Roughly 1.4 GB once the models are downloaded. macOS is not available yet.';

/** The whole site, as plain text, for a system prompt. */
export function knowledgeText() {
  const plan = (k) => {
    const p = PLANS[k];
    return `- ${p.name}: ${p.price}, about ${p.minutes} conversation minutes a month. ${p.includes}`;
  };
  return [
    'PRODUCT: AI Interpreter — real-time interpreting for online calls, by Thelaywala (Karachi).',
    'It gives you live captions of what the other person says, and speaks what you say into a virtual microphone in their language.',
    '',
    'HOW IT WORKS',
    ...STEPS.map(([h, p], i) => `${i + 1}. ${h} — ${p}`),
    '',
    'WHAT IT DOES NOT DO',
    ...NOT_DOES.map((t) => `- ${t}`),
    '',
    'PRIVACY',
    PRIVACY.lead,
    'Stored on your computer:', ...PRIVACY.stored.map((t) => `- ${t}`),
    'Sent to our server:', ...PRIVACY.sent.map((t) => `- ${t}`),
    'Never sent anywhere:', ...PRIVACY.never.map((t) => `- ${t}`),
    PRIVACY.offline,
    '',
    'LANGUAGES (measured status — do not describe any pair as working beyond this)',
    ...LANGUAGE_ROWS.map(([pair, status]) => `- ${pair}: ${status}`),
    '',
    'Answer language questions from that list and nothing else. Four pairs are',
    'verified and work in both directions today: French, Spanish, German and',
    'Portuguese, each with English.',
    'Arabic, Hindi, Urdu and Chinese are not available yet - say',
    '"coming soon" and do not promise a date, because none has been set.',
    'If asked why one is not ready, the honest answer is that it has not passed',
    'the end-to-end check yet, or there is no voice we can ship for it. Do not',
    'quote scores, model names or licences: those are internal.',
    'Urdu specifically: if it arrives it will be captions only at first, because',
    'there is no Urdu voice available to speak it. It is not available now, and',
    'that is a plan rather than a promise.',
    LANGUAGE_CAVEAT,
    '',
    'PRICING (provisional — the PRD sets these and real cost per conversation minute must be calculated before launch)',
    ...Object.keys(PLANS).map(plan),
    'Teams: later. Shared billing and per-seat minutes are not built yet.',
    'There is no plan or subscription table yet, so everyone is on Free.',
    '',
    'REQUIREMENTS',
    REQUIREMENTS,
    '',
    'FAQ',
    ...QA.map(([q, a]) => `Q: ${q}\nA: ${a}`),
  ].join('\n');
}

/* The six sentences Try a line offers, and the diagram replays. The French was
   written once and reviewed; nothing here is translated at runtime. */
export const CAPTION_PAIRS = [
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

/* One sentence through the pipeline, as a diagram.
 *
 * `readout` is two words at most: the tiles are 160px squares and a sentence in
 * one would wrap to a word a line. The sentence itself lives on its own full-
 * width line under the row, where there is space to read it.
 *
 * `readout` is what the tile shows while it is working, `explain` is what a
 * reader gets on hover, `narrate` is Echo's line for that stage. None of them
 * carries a number: this is a schematic of what happens, and the moment it
 * starts showing milliseconds it reads as a measurement, which it is not. The
 * measured figures live in lib/measured.js and appear once, on the 00:14
 * ribbon, with the machine they were taken on named next to them. */
export const PIPELINE = [
  { key: 'audio', label: 'Call audio', readout: 'their voice',
    explain: 'This is the call already playing on your computer. The app listens to it; it never joins the meeting.',
    narrate: 'I hear the call on your computer.' },
  { key: 'listen', label: 'Listen', readout: 'speech detected',
    explain: 'It waits until a sentence has actually finished, so it does not translate half of one.',
    narrate: 'I wait for the sentence to finish.' },
  { key: 'transcribe', label: 'Transcribe', readout: 'written down',
    explain: 'What was said is written down in the language it was said in.',
    narrate: 'I write down what they said, in their language.' },
  { key: 'translate', label: 'Translate', readout: 'translated',
    explain: 'The sentence is translated on this machine. No request leaves it.',
    narrate: 'I translate it here, on this machine.' },
  { key: 'speak', label: 'Speak', readout: 'spoken',
    explain: 'A voice reads the translation aloud, synthesised on your computer.',
    narrate: 'I read it out in your language.' },
  { key: 'cable', label: 'Cable → call', readout: 'arrived',
    explain: 'The voice goes into a virtual microphone your call app is already listening to.',
    narrate: 'And it arrives in the call.' },
];

export const PIPELINE_NOTE =
  'Every stage runs on your computer. Nothing here is a measurement.';
