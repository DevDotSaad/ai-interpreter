import Doc from '../components/marketing/Doc';

export const metadata = { title: 'Languages — AI Interpreter' };

/* Every row here comes from bench/RESULTS-multilang-pipeline.md: two full runs
   per language through the real call path, scored on a recording of what the
   far end would have received. Nothing is listed as verified on the strength of
   a model existing. */
const ROWS = [
  ['French ⇄ English', 'Verified', 'ok',
   'Both directions, twice. 18 and 20 of 20 sentences recoverable from a recording of the call path.',
   '18 / 20 · 20 / 20', '5.3–7.0 s', 'Yes'],
  ['English → Spanish', 'Partial', '',
   'Outgoing only, and the second run fell below the bar. Spanish → English is refused: that model returns the same loop for every input.',
   '18 / 20 · 15 / 20', '4.3 s', 'Yes'],
  ['Arabic ⇄ English', 'Partial', '',
   'Both directions run and neither met the bar. Numbers came back wrong in particular — a phone number became a sum of millions.',
   '13 / 20 · 13 / 20', '8.0–8.2 s', 'Yes'],
  ['English → Hindi', 'Partial', '',
   'Outgoing only, and it could not be scored reliably: the same measurement gave 11 of 21 and 0 of 20 on two identical runs. Hindi → English is refused — the transcriber returns Hindi in Perso-Arabic script, which the Devanagari model cannot read, so the English came out as nonsense.',
   'not scorable', '9.2–9.5 s', 'Yes'],
  ['Urdu ⇄ English', 'Not yet', '',
   'No Urdu voice exists, so nothing can be spoken to the far end at all. The translation is wrong in both directions as well: “pushed to AWS” came back as “pushed into a clay pot”.',
   '—', '—', 'No'],
];

export default function Page() {
  return (
    <Doc title="Languages"
         lead="Measured status only. A pair appears here as verified when it has been run end to end and scored on a recording of the call — not because a model lists the language.">
      <table className="mkLangs">
        <thead>
          <tr>
            <th>Pair</th><th>Status</th><th>On the cable</th>
            <th>Latency</th><th>Voice</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([pair, status, cls, note, cable, lat, voice]) => (
            <tr key={pair}>
              <td>{pair}</td>
              <td><span className={`mkTag ${cls}`}>{status}</span></td>
              <td style={{ whiteSpace: 'nowrap' }}>{cable}</td>
              <td style={{ whiteSpace: 'nowrap' }}>{lat}</td>
              <td>{voice}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>What these numbers are</h2>
      <p>
        Each language was run twice through the same rig: its own speech played
        into the call, twenty English sentences fed in as the microphone, and
        the virtual cable recorded for the whole run. “On the cable” is how many
        of those twenty sentences an independent transcriber could find in that
        recording — what the far end actually received, not what the software
        believed it had sent. Latency is the median for a sentence to reach the
        cable, measured on this machine with both directions running at once.
      </p>
      <p>
        <strong>Machine accuracy is not a native-speaker check.</strong> These
        are transcribers scoring transcribers. No native speaker of Spanish,
        Hindi, Arabic or Urdu has reviewed any of this output, and the test
        sentences in those languages were written by a machine too. A pair can
        pass every number here and still read badly to someone who speaks it.
      </p>
      <p>
        Two things keep a pair off the verified list: a model that is measurably
        broken, and a model nobody who speaks the language has checked. The
        second is the more common one, and it is why this table is shorter than
        the list of languages the underlying models advertise.
      </p>
    </Doc>
  );
}
