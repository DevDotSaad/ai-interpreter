import Doc from '../components/marketing/Doc';

export const metadata = { title: 'FAQ — AI Interpreter' };

const QA = [
  ['Does it join my meeting?',
   'No. It listens to the call audio already playing on your computer, and speaks into a virtual microphone you select in the call app. Nobody sees an extra participant.'],
  ['Can the other side tell?',
   'They hear a synthesised voice speaking their language. Nothing announces the app, and the overlay you read is excluded from screen-share.'],
  ['Does my audio go to a server?',
   'No. Speech recognition, translation and the voice all run on your machine. What we receive is the length of each session, the language pair and a device name, so your minutes can be counted.'],
  ['How fast is it?',
   'On the machine it was built and measured on, the far end hears the translation about three seconds after the sentence ends. Most of that is transcription.'],
  ['Which languages actually work?',
   'French and English are verified in both directions. The rest are listed with their measured status on the languages page — including the ones that are not shipped.'],
  ['What do I need?',
   'Windows 10 or 11, and roughly 1.4 GB of disk once the models are downloaded. It runs on four CPU cores; more cores means lower latency.'],
  ['Is there a macOS version?',
   'Not yet. The audio plumbing it depends on is Windows-specific and macOS is a separate piece of work.'],
  ['Are transcripts saved?',
   'Not by default, anywhere. If that changes it will be something you turn on, not something you discover.'],
];

export default function Page() {
  return (
    <Doc title="Questions" lead="The ones worth answering before you download anything.">
      <div style={{ display: 'grid', gap: 26 }}>
        {QA.map(([q, a]) => (
          <div key={q}>
            <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 17.5, margin: '0 0 6px', fontWeight: 600 }}>{q}</h2>
            <p style={{ margin: 0, color: 'var(--mk-muted)', lineHeight: 1.7 }}>{a}</p>
          </div>
        ))}
      </div>
    </Doc>
  );
}
