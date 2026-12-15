// Streams a chat completion from the API gateway, which forwards it to model-orchestration.
// The stream is Server-Sent Events: message_start, content_delta*, then message_end or error.
// Aborting the fetch closes the connection, which also stops the model on the server.
import { apiFetch } from './apiClient';

function handleEvent(raw, onChunk) {
  let event = 'message';
  const dataLines = [];
  for (const line of raw.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim();
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart());
    // Lines starting with ":" are keep-alive comments.
  }
  if (!dataLines.length) return null;
  const data = JSON.parse(dataLines.join('\n'));

  if (event === 'content_delta' && data.content) onChunk(data.content);
  if (event === 'error') throw new Error(data.message ?? 'The model stopped with an error.');
  if (event === 'message_end') return data.finish_reason ?? 'stop';
  return null;
}

/**
 * @param {object} options
 * @param {{role: string, content: string}[]} options.messages
 * @param {string} options.model  Model configuration id.
 * @param {AbortSignal} options.signal
 * @param {(text: string) => void} options.onChunk  Called with each piece of text as it arrives.
 * @returns {Promise<{source: 'api', finishReason: string | null}>}
 */
export async function streamChat({ messages, model, signal, onChunk }) {
  const response = await apiFetch('/api/v1/chat/completions', {
    method: 'POST',
    headers: { Accept: 'text/event-stream' },
    body: { model, messages, stream: true },
    signal,
  });
  if (!response.body) throw new Error('The model server sent an empty response.');

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  let finishReason = null;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value.replace(/\r\n/g, '\n');

      const events = buffer.split('\n\n');
      buffer = events.pop();
      for (const event of events) finishReason = handleEvent(event, onChunk) ?? finishReason;
    }
  } finally {
    reader.releaseLock();
  }

  if (!finishReason) throw new Error('The response ended unexpectedly.');
  return { source: 'api', finishReason };
}
