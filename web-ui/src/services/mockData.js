export const MODELS = [
  {
    id: 'ollama-local',
    label: 'Local – Ollama',
    name: 'Qwen2.5 Coder 7B',
    modelId: 'qwen2.5-coder:7b',
    engine: 'Ollama',
    environment: 'Local',
    description: 'Runs on your machine. Good for quick experiments.',
  },
  {
    id: 'vllm-prod',
    label: 'Production – vLLM',
    name: 'Qwen2.5 Coder 32B',
    modelId: 'Qwen/Qwen2.5-Coder-32B-Instruct',
    engine: 'vLLM',
    environment: 'Production',
    description: 'Served from an AWS GPU instance. Better for larger tasks.',
  },
];

export const DEFAULT_MODEL_ID = MODELS[0].id;

export function getModel(id) {
  return MODELS.find((m) => m.id === id) ?? MODELS[0];
}

export const MCP_SERVERS = [
  {
    id: 'mcp_github',
    name: 'GitHub',
    url: 'stdio://mcp-server-github',
    status: 'connected',
    tools: ['search_repositories', 'get_file_contents', 'create_issue', 'list_pull_requests'],
  },
  {
    id: 'mcp_filesystem',
    name: 'Filesystem',
    url: 'stdio://mcp-server-filesystem',
    status: 'connected',
    tools: ['read_file', 'write_file', 'list_directory', 'search_files'],
  },
  {
    id: 'mcp_docs',
    name: 'Project docs',
    url: 'http://localhost:8931/mcp',
    status: 'disconnected',
    tools: ['search_docs', 'get_page'],
  },
];

export const SUGGESTIONS = [
  {
    title: 'Write a function',
    prompt: 'Write a Python function that retries an HTTP request with exponential backoff.',
  },
  {
    title: 'Explain code',
    prompt: 'Explain what this does: `const debounced = useMemo(() => debounce(save, 300), [save]);`',
  },
  {
    title: 'Find a bug',
    prompt: 'Why does my React effect run twice in development, and is it a bug?',
  },
  {
    title: 'Plan infrastructure',
    prompt: 'Outline a Terraform layout for serving an LLM with vLLM on an AWS GPU instance.',
  },
];
