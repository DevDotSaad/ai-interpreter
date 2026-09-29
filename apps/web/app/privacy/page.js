import Doc from '../components/marketing/Doc';

export const metadata = { title: 'Privacy — AI Interpreter' };

export default function Page() {
  return (
    <Doc title="Nothing leaves this machine."
         lead="Speech recognition, translation and the synthesised voice all run on your computer. That is an architectural decision, recorded in ADR 0003, not a setting you have to find.">
      <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 19 }}>Stored on your computer</h2>
      <ul style={{ color: 'var(--mk-muted)', lineHeight: 1.75 }}>
        <li>The speech, translation and voice models, downloaded once.</li>
        <li>Your settings: languages, direction, and the names you want kept intact.</li>
        <li>A usage record per session — when it started, how long it ran, which languages.</li>
      </ul>

      <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 19, marginTop: 32 }}>Sent to our server</h2>
      <ul style={{ color: 'var(--mk-muted)', lineHeight: 1.75 }}>
        <li>The length of each session, the language pair, and a device name.</li>
        <li>That is what counts your conversation minutes. It is the whole payload.</li>
      </ul>

      <h2 style={{ fontFamily: 'var(--font-poppins)', fontSize: 19, marginTop: 32 }}>Never sent, anywhere</h2>
      <ul style={{ color: 'var(--mk-muted)', lineHeight: 1.75 }}>
        <li>Your call audio, and your microphone.</li>
        <li>The text of anything said on the call, in either language.</li>
        <li>Transcripts are not stored by default — not locally, and not by us.</li>
      </ul>

      <p style={{ color: 'var(--mk-muted)', marginTop: 32, lineHeight: 1.7 }}>
        If a session cannot reach the server, the usage record waits on your
        computer and is sent the next time you are online. It never contains
        anything but the numbers above.
      </p>
    </Doc>
  );
}
