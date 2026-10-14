import Doc from '../components/marketing/Doc';
import { LANGUAGE_ROWS as ROWS, LANGUAGE_CAVEAT } from '../../lib/content';

export const metadata = { title: 'Languages — AI Interpreter' };

/**
 * Two states and nothing else.
 *
 * This page used to print the score each pair reached, the latency, and a
 * paragraph of why each one fell short. That was honest but it was engineering
 * detail: a visitor deciding whether the product covers their language does not
 * need to know which model loops on Spanish or which script a transcriber
 * returns Hindi in. Those findings live in bench/ and have not been deleted.
 *
 * What stays is the rule a pair has to meet before it appears as verified, and
 * the caveat that a machine score is not a native speaker.
 */
export default function Page() {
  return (
    <Doc title="Languages"
         lead="Four languages are verified in both directions today. A pair is listed as verified only after it has been run end to end, both ways, and checked against a recording of the call itself — not because a model claims to support it.">
      <table className="mkLangs">
        <thead>
          <tr><th>Pair</th><th>Status</th></tr>
        </thead>
        <tbody>
          {ROWS.map(([pair, status, cls]) => (
            <tr key={pair}>
              <td>{pair}</td>
              <td><span className={`mkTag ${cls}`}>{status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>What “verified” means here</h2>
      <p>
        Each verified pair was run twice through the whole thing: speech in the
        far-end language played into the call, twenty English sentences fed in as
        the microphone, and the virtual cable recorded for the entire run. The
        test is how many of those twenty sentences an independent transcriber
        could find in that recording — what the far end actually received, not
        what the software believed it had sent.
      </p>
      <p>
        {LANGUAGE_CAVEAT} A pair can pass every check here and still read badly
        to someone who speaks it.
      </p>
      <p>
        A language stays on the “coming soon” list for one of two reasons: it has
        not cleared that test yet, or there is no voice for it we are able to
        ship. Being close is not enough to move it.
      </p>
    </Doc>
  );
}
