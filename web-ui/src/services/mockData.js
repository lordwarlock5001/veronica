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
