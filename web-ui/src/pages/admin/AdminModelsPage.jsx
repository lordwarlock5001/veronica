import { useState } from 'react';
import { Activity, Pencil, Plus, Trash2, Users } from 'lucide-react';
import Button, { IconButton } from '../../components/common/Button';
import { Badge, ConfirmModal, Notice, PageHeader, formatDate, useLoad } from '../../components/admin/parts';
import ModelFormModal from '../../components/admin/ModelFormModal';
import ModelAccessModal from '../../components/admin/ModelAccessModal';
import { deleteModel, getProviders, listModels, testModel } from '../../services/adminService';

const HEALTH_TONE = { healthy: 'success', unhealthy: 'danger', unknown: 'neutral' };

export default function AdminModelsPage() {
  const models = useLoad(listModels);
  const providers = useLoad(getProviders);
  const [modal, setModal] = useState(null); // {type: 'form' | 'access' | 'delete', model?}
  const [testing, setTesting] = useState(null);
  const [message, setMessage] = useState(null);

  const labelOf = (id) => providers.data?.providers.find((p) => p.id === id)?.label ?? id;

  const runTest = async (model) => {
    setTesting(model.id);
    setMessage(null);
    try {
      const result = await testModel(model.id);
      setMessage(
        result.status === 'healthy'
          ? { tone: 'info', text: `${model.name} responded in ${Math.round(result.latency_ms)} ms.` }
          : { tone: 'error', text: `${model.name} is unhealthy (${result.error?.code ?? 'unknown'}): ${result.error?.message ?? ''}` },
      );
      models.reload();
    } catch (err) {
      setMessage({ tone: 'error', text: err.message });
    }
    setTesting(null);
  };

  const error = models.error || providers.error;

  return (
    <>
      <PageHeader
        title="Models"
        description="The models people can chat with. Each one runs on a provider; users only see the ones you grant them."
        actions={
          <Button onClick={() => setModal({ type: 'form' })} disabled={!providers.data}>
            <Plus size={16} /> Add model
          </Button>
        }
      />
      {error && <Notice tone="error">{error}</Notice>}
      {message && <Notice tone={message.tone}>{message.text}</Notice>}

      <div className="table-wrap" aria-busy={models.loading}>
        <table className="table">
          <thead>
            <tr>
              <th>Model</th>
              <th>Provider</th>
              <th>Environment</th>
              <th>Health</th>
              <th>Status</th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {models.data?.map((m) => (
              <tr key={m.id}>
                <td>
                  <strong>{m.name}</strong>
                  <span className="table__sub">
                    <code>{m.model_id}</code> · {m.id}
                  </span>
                </td>
                <td>{labelOf(m.provider)}</td>
                <td>{m.environment}</td>
                <td>
                  <Badge tone={HEALTH_TONE[m.health?.status] ?? 'neutral'}>{m.health?.status ?? 'unknown'}</Badge>
                  {m.health?.checked_at && <span className="table__sub">checked {formatDate(m.health.checked_at)}</span>}
                </td>
                <td>
                  <Badge tone={m.is_active ? 'success' : 'warning'}>{m.is_active ? 'active' : 'inactive'}</Badge>
                </td>
                <td className="table__actions">
                  <IconButton label={`Test ${m.name}`} disabled={testing === m.id} onClick={() => runTest(m)}>
                    <Activity size={16} />
                  </IconButton>
                  <IconButton label={`Who can use ${m.name}`} onClick={() => setModal({ type: 'access', model: m })}>
                    <Users size={16} />
                  </IconButton>
                  <IconButton label={`Edit ${m.name}`} onClick={() => setModal({ type: 'form', model: m })}>
                    <Pencil size={16} />
                  </IconButton>
                  <IconButton label={`Delete ${m.name}`} onClick={() => setModal({ type: 'delete', model: m })}>
                    <Trash2 size={16} />
                  </IconButton>
                </td>
              </tr>
            ))}
            {models.data?.length === 0 && (
              <tr>
                <td colSpan={6} className="admin__empty">
                  No models yet. Add one to let people chat.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {modal?.type === 'form' && providers.data && (
        <ModelFormModal model={modal.model} providers={providers.data.providers} onSaved={models.reload} onClose={() => setModal(null)} />
      )}
      {modal?.type === 'access' && <ModelAccessModal model={modal.model} onClose={() => setModal(null)} />}
      {modal?.type === 'delete' && (
        <ConfirmModal
          title="Delete model"
          message={`Delete ${modal.model.name}? Everyone loses access to it. This can’t be undone.`}
          onConfirm={async () => {
            await deleteModel(modal.model.id);
            models.reload();
          }}
          onClose={() => setModal(null)}
        />
      )}
    </>
  );
}
