import Doc from '../components/marketing/Doc';
import { LANGUAGE_ROWS as ROWS, LANGUAGE_CAVEAT } from '../../lib/content';

export const metadata = { title: 'Languages — AI Interpreter' };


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
        {LANGUAGE_CAVEAT} A pair can pass every number here and still read
        badly to someone who speaks it.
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
