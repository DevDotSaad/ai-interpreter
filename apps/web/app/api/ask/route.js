import { knowledgeText } from '../../../lib/content';

/**
 * Echo's answers.
 *
 * The key lives here and only here. It is read from the environment on the
 * server, never sent to the browser, and the client is given a stream of text
 * with no model, no key and no prompt in it.
 *
 * The rule the system prompt enforces is the whole point: Echo answers from the
 * site's own content and says "I don't know yet" otherwise. A support assistant
 * that invents a latency figure or promises a language that is not shipped
 * costs more than it saves, and this product's language page exists precisely
 * because unmeasured claims were not acceptable.
 */
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const MODEL = 'claude-sonnet-5-5';
const WINDOW_MS = 60_000;
const MAX_PER_WINDOW = 10;
const MAX_QUESTION = 400;

/* Per-process and deliberately simple. This is one small marketing site; a
   shared store would be the right answer behind more than one instance, and
   that is a note for whoever adds the second one. */
const hits = new Map();

function rateLimited(ip) {
  const now = Date.now();
  const recent = (hits.get(ip) || []).filter((t) => now - t < WINDOW_MS);
  recent.push(now);
  hits.set(ip, recent);
  if (hits.size > 5000) {
    for (const [k, v] of hits) if (!v.some((t) => now - t < WINDOW_MS)) hits.delete(k);
  }
  return recent.length > MAX_PER_WINDOW;
}

const SYSTEM = `You are Echo, the assistant on the AI Interpreter website.

Answer ONLY from the site content below. It is everything you know.

- If the content does not answer the question, say "I don't know yet" and, where
  it helps, point at the page that would carry the answer once it exists.
- Never state a number, a measurement, a result, a percentage or a date that is
  not written below. Do not estimate, round, or infer one.
- Never say a language pair works beyond the measured status given below.
- Do not invent features, integrations, timelines or prices.
- Two to four sentences. Plain, direct, no marketing voice, no exclamation
  marks. British spelling.
- You are not a salesperson. If something is not ready, say so plainly.

=== SITE CONTENT ===
${knowledgeText()}
=== END SITE CONTENT ===`;

export async function POST(req) {
  const key = process.env.ANTHROPIC_API_KEY;
  if (!key) {
    // The UI shows "Echo is offline". It never shows an answer we did not get.
    return Response.json(
      { error: 'offline', message: 'Echo is offline: no ANTHROPIC_API_KEY is configured.' },
      { status: 503 },
    );
  }

  const ip = req.headers.get('x-forwarded-for')?.split(',')[0].trim()
    || req.headers.get('x-real-ip') || 'local';
  if (rateLimited(ip)) {
    return Response.json(
      { error: 'rate_limited', message: 'That is a lot of questions at once. Try again in a minute.' },
      { status: 429 },
    );
  }

  let question = '';
  try {
    question = String((await req.json())?.question || '').trim().slice(0, MAX_QUESTION);
  } catch {
    question = '';
  }
  if (!question) {
    return Response.json({ error: 'empty', message: 'Ask a question first.' }, { status: 400 });
  }

  let upstream;
  try {
    upstream = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'x-api-key': key,
        'anthropic-version': '2023-06-01',
      },
      body: JSON.stringify({
        model: MODEL,
        max_tokens: 400,
        stream: true,
        system: SYSTEM,
        messages: [{ role: 'user', content: question }],
      }),
    });
  } catch {
    return Response.json(
      { error: 'upstream', message: 'Echo could not be reached just now.' },
      { status: 502 },
    );
  }

  if (!upstream.ok || !upstream.body) {
    const detail = await upstream.text().catch(() => '');
    console.error('[ask] upstream', upstream.status, detail.slice(0, 300));
    return Response.json(
      { error: 'upstream', message: 'Echo could not be reached just now.' },
      { status: 502 },
    );
  }

  // Anthropic streams server-sent events; the browser is handed plain text, so
  // nothing about the model or the prompt crosses the wire.
  const stream = new ReadableStream({
    async start(controller) {
      const reader = upstream.body.getReader();
      const decoder = new TextDecoder();
      const encoder = new TextEncoder();
      let buffer = '';
      try {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() || '';
          for (const line of lines) {
            if (!line.startsWith('data:')) continue;
            const raw = line.slice(5).trim();
            if (!raw || raw === '[DONE]') continue;
            try {
              const ev = JSON.parse(raw);
              if (ev.type === 'content_block_delta' && ev.delta?.type === 'text_delta') {
                controller.enqueue(encoder.encode(ev.delta.text));
              }
            } catch {
              /* a partial frame; the next chunk completes it */
            }
          }
        }
      } catch (e) {
        console.error('[ask] stream', e);
      } finally {
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      'content-type': 'text/plain; charset=utf-8',
      'cache-control': 'no-store',
    },
  });
}
