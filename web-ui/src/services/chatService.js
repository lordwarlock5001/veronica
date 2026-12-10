// Streams a chat completion from an OpenAI-compatible endpoint (vLLM serves
// one at /v1/chat/completions) using fetch and ReadableStream. When no backend
// is configured, or the configured one can't be reached, it reads from the
// in-browser mock instead, through the same parsing path.
import { mockChatCompletion } from './mockStreamApi';

const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');

async function openStream(payload, signal) {
  if (!API_URL) {
    return { response: await mockChatCompletion(payload, { signal }), source: 'mock' };
  }
  try {
    const response = await fetch(`${API_URL}/v1/chat/completions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify({ ...payload, stream: true }),
      signal,
    });
    return { response, source: 'api' };
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    // Backend unreachable: fall back to the mock so the UI stays usable.
    return { response: await mockChatCompletion(payload, { signal }), source: 'mock' };
  }
}

async function readErrorMessage(response) {
  try {
    const data = await response.json();
    return data?.error?.message ?? data?.message ?? null;
  } catch {
    return null;
  }
}

/**
 * @param {object} options
 * @param {{role: string, content: string}[]} options.messages
 * @param {string} options.model  Model identifier sent to the server.
 * @param {AbortSignal} options.signal
 * @param {(text: string) => void} options.onChunk  Called with each piece of text as it arrives.
 * @returns {Promise<{source: 'api' | 'mock'}>}
 */
export async function streamChat({ messages, model, signal, onChunk }) {
  const { response, source } = await openStream({ model, messages }, signal);

  if (!response.ok) {
    const detail = await readErrorMessage(response);
    throw new Error(detail ?? `The model server responded with status ${response.status}.`);
  }
  if (!response.body) {
    throw new Error('The model server sent an empty response.');
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;

      const events = buffer.split('\n\n');
      buffer = events.pop();

      for (const event of events) {
        for (const line of event.split('\n')) {
          if (!line.startsWith('data:')) continue;
          const data = line.slice(5).trim();
          if (data === '[DONE]') return { source };

          const parsed = JSON.parse(data);
          if (parsed.error) throw new Error(parsed.error.message ?? 'The model stopped with an error.');
          const text = parsed.choices?.[0]?.delta?.content;
          if (text) onChunk(text);
        }
      }
    }
  } finally {
    reader.releaseLock();
  }

  return { source };
}
