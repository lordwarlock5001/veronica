// The models the signed-in user may chat with (granted by an admin in model-orchestration).
import { apiJson } from './apiClient';

const ENVIRONMENTS = { local: 'Local', dev: 'Development', staging: 'Staging', prod: 'Production' };

export const NO_MODEL = {
  id: null,
  name: 'No model available',
  label: 'No model available',
  provider: 'other',
  modelId: '',
  environment: 'Local',
  isDefault: false,
};

function toModel(m) {
  return {
    id: m.id,
    name: m.name,
    label: m.name,
    provider: m.provider ?? 'other',
    modelId: m.model_id,
    environment: ENVIRONMENTS[m.environment] ?? m.environment,
    isDefault: Boolean(m.is_default),
  };
}

export async function fetchModels() {
  const models = await apiJson('/api/v1/models');
  // An admin gets every configuration, including inactive ones.
  return models.filter((m) => m.is_active !== false).map(toModel);
}

const PROVIDER_LABELS = { anthropic: 'Claude', bedrock: 'AWS Bedrock', vllm: 'vLLM', ollama: 'Ollama', other: 'Other' };
const PROVIDER_ORDER = Object.keys(PROVIDER_LABELS);

// Groups models by provider (Claude, AWS Bedrock, ...). Keeps the models' own order inside a group.
export function groupModelsByProvider(models) {
  const groups = new Map();
  for (const model of models) {
    if (!groups.has(model.provider)) groups.set(model.provider, []);
    groups.get(model.provider).push(model);
  }
  const rank = (id) => (PROVIDER_ORDER.includes(id) ? PROVIDER_ORDER.indexOf(id) : PROVIDER_ORDER.length - 1);
  return [...groups.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([id, items]) => ({ id, label: PROVIDER_LABELS[id] ?? id, models: items }));
}
