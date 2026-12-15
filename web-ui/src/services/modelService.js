// The models the signed-in user may chat with (granted by an admin in model-orchestration).
import { apiJson } from './apiClient';

const ENVIRONMENTS = { local: 'Local', dev: 'Development', staging: 'Staging', prod: 'Production' };

export const NO_MODEL = {
  id: null,
  name: 'No model available',
  label: 'No model available',
  modelId: '',
  environment: 'Local',
  isDefault: false,
};

function toModel(m) {
  return {
    id: m.id,
    name: m.name,
    label: m.name,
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
