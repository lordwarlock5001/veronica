// In-browser stand-in for an OpenAI-compatible streaming endpoint (the API
// vLLM exposes). It returns a real Response whose body is a ReadableStream of
// server-sent events, so the client reads it exactly as it would read the
// network. Only this mock paces its output, to imitate a model producing
// tokens; the client renders each chunk the moment it arrives.

const MOCK_TOKEN_INTERVAL_MS = 16;

const RESPONSES = [
  {
    match: /backoff|retry|retries/i,
    text: `Here's a small, dependency-light version using \`requests\`. It retries on connection errors and on 5xx/429 responses, and doubles the wait each time with a bit of jitter so many clients don't retry in lockstep.

\`\`\`python
import random
import time

import requests


def get_with_backoff(url, *, max_attempts=5, base_delay=0.5, timeout=10):
    """GET a URL, retrying transient failures with exponential backoff."""
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.get(url, timeout=timeout)
            if response.status_code < 500 and response.status_code != 429:
                return response
        except requests.ConnectionError:
            if attempt == max_attempts:
                raise

        if attempt == max_attempts:
            response.raise_for_status()

        delay = base_delay * 2 ** (attempt - 1)
        time.sleep(delay + random.uniform(0, delay / 2))
\`\`\`

A few things worth knowing:

- **4xx errors aren't retried** (except 429), since sending the same bad request again won't help.
- If the server sends a \`Retry-After\` header, prefer that value over your own delay.
- For anything beyond a script, \`urllib3.util.Retry\` mounted on a \`requests.Session\` gives you the same behavior with less code.`,
  },
  {
    match: /effect|twice|strict/i,
    text: `It's not a bug. In development, **React Strict Mode** mounts every component, unmounts it, and mounts it again. Your effect runs, its cleanup runs, then it runs once more.

React does this on purpose to surface effects that don't clean up after themselves. In a production build it runs once.

The fix is to make the effect safe to run twice, usually by returning a cleanup:

\`\`\`jsx
useEffect(() => {
  const controller = new AbortController();

  fetch(\`/api/projects/\${id}\`, { signal: controller.signal })
    .then((res) => res.json())
    .then(setProject)
    .catch((err) => {
      if (err.name !== 'AbortError') setError(err);
    });

  return () => controller.abort();
}, [id]);
\`\`\`

If the effect starts a subscription, timer, or socket, the cleanup should stop it. If it can't be made repeatable (like logging a page view), move it into an event handler or guard it at the data layer.`,
  },
  {
    match: /terraform|vllm|gpu|aws|infra/i,
    text: `A layout that keeps reusable pieces separate from each environment:

\`\`\`text
terraform/
├── modules/
│   ├── network/        # VPC, subnets, security groups
│   ├── gpu-instance/   # EC2 (g5/g6), EBS for model weights, IAM role
│   └── inference-lb/   # ALB + target group on port 8000
└── environments/
    ├── dev/main.tf
    └── prod/main.tf
\`\`\`

The GPU module is the interesting part:

\`\`\`hcl
resource "aws_instance" "inference" {
  ami                    = var.dlami_id        # Deep Learning AMI with NVIDIA drivers
  instance_type          = var.instance_type   # e.g. "g5.2xlarge"
  subnet_id              = var.subnet_id
  vpc_security_group_ids = [aws_security_group.inference.id]
  iam_instance_profile   = aws_iam_instance_profile.inference.name

  root_block_device {
    volume_size = 200   # room for model weights and the HF cache
    volume_type = "gp3"
  }

  tags = { Name = "veronica-vllm-\${var.environment}" }
}
\`\`\`

Then let Ansible take over: install Docker and the NVIDIA container toolkit, pull the vLLM image, and run it with \`--model\` and \`--max-model-len\` set for your GPU's memory.

| Instance | GPU | Fits comfortably |
|---|---|---|
| g5.xlarge | A10G 24 GB | 7B models |
| g5.12xlarge | 4× A10G | 32B with tensor parallelism |`,
  },
];

const FALLBACK = `Here's a starting point. This hook keeps a value in sync with \`localStorage\` and stays consistent across tabs:

\`\`\`javascript
import { useEffect, useState } from 'react';

export function useLocalStorage(key, initialValue) {
  const [value, setValue] = useState(() => {
    const stored = localStorage.getItem(key);
    return stored !== null ? JSON.parse(stored) : initialValue;
  });

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(value));
  }, [key, value]);

  useEffect(() => {
    const onStorage = (event) => {
      if (event.key === key && event.newValue !== null) {
        setValue(JSON.parse(event.newValue));
      }
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, [key]);

  return [value, setValue];
}
\`\`\`

Tell me more about what you're building (language, framework, and what's going wrong) and I'll tailor the answer. You can paste code directly into the message.`;

function pickResponse(prompt) {
  return RESPONSES.find((r) => r.match.test(prompt))?.text ?? FALLBACK;
}

function toEvent(payload) {
  return `data: ${typeof payload === 'string' ? payload : JSON.stringify(payload)}\n\n`;
}

export function mockChatCompletion({ messages, model }, { signal } = {}) {
  const prompt = [...messages].reverse().find((m) => m.role === 'user')?.content ?? '';

  if (/simulate error/i.test(prompt)) {
    return Promise.resolve(
      new Response(JSON.stringify({ error: { message: `${model} is not loaded on the server.` } }), {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
  }

  const tokens = pickResponse(prompt).match(/\s*\S+|\s+/g) ?? [];
  const encoder = new TextEncoder();
  let index = 0;
  let timer;

  const body = new ReadableStream({
    start(controller) {
      signal?.addEventListener('abort', () => {
        clearTimeout(timer);
        try {
          controller.error(new DOMException('The request was stopped.', 'AbortError'));
        } catch {
          // Stream already closed.
        }
      });
    },
    pull(controller) {
      return new Promise((resolve) => {
        timer = setTimeout(() => {
          if (signal?.aborted) return resolve();
          if (index < tokens.length) {
            controller.enqueue(encoder.encode(toEvent({ choices: [{ delta: { content: tokens[index] } }] })));
            index += 1;
          } else {
            controller.enqueue(encoder.encode(toEvent('[DONE]')));
            controller.close();
          }
          resolve();
        }, MOCK_TOKEN_INTERVAL_MS);
      });
    },
  });

  return Promise.resolve(
    new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }),
  );
}
