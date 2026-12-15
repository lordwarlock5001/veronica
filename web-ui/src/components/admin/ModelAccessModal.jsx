import { useState } from 'react';
import Modal from '../common/Modal';
import Button from '../common/Button';
import { Badge, CheckField, Notice, SelectField, useLoad } from './parts';
import { grantModel, listModelAccess, listUsers, revokeModel } from '../../services/adminService';

export default function ModelAccessModal({ model, onClose }) {
  const grants = useLoad(() => listModelAccess(model.id), [model.id]);
  const users = useLoad(() => listUsers({ limit: 100 }));
  const [pick, setPick] = useState('');
  const [makeDefault, setMakeDefault] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const byId = new Map((users.data?.items ?? []).map((u) => [u.id, u]));
  const grantedIds = new Set((grants.data ?? []).map((g) => g.user_id));
  const available = (users.data?.items ?? []).filter((u) => u.is_active && !grantedIds.has(u.id));

  const act = async (fn) => {
    setBusy(true);
    setError('');
    try {
      await fn();
      await grants.reload();
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  };

  return (
    <Modal title={`Who can use ${model.name}`} onClose={onClose}>
      <div className="modal__form">
        <p className="modal__note">Admins can always use every model. Everyone else needs to be listed here.</p>
        {(grants.error || users.error) && <Notice tone="error">{grants.error || users.error}</Notice>}
        <ul className="access-list">
          {(grants.data ?? []).map((g) => {
            const u = byId.get(g.user_id);
            return (
              <li key={g.user_id}>
                <span>
                  {u ? `${u.full_name || u.username} (${u.email})` : g.user_id} {g.is_default && <Badge tone="accent">default</Badge>}
                </span>
                <Button variant="ghost" size="sm" disabled={busy} onClick={() => act(() => revokeModel(g.user_id, model.id))}>
                  Remove
                </Button>
              </li>
            );
          })}
          {grants.data?.length === 0 && <li className="admin__empty">Nobody yet.</li>}
        </ul>
        {available.length > 0 && (
          <div className="access-add">
            <SelectField label="Give access to" value={pick} onChange={(e) => setPick(e.target.value)} hint={users.data?.total > 100 ? 'Showing the newest 100 users.' : undefined}>
              <option value="">Choose a user…</option>
              {available.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name || u.username} ({u.email})
                </option>
              ))}
            </SelectField>
            <CheckField label="Use as their default" checked={makeDefault} onChange={(e) => setMakeDefault(e.target.checked)} />
            <Button
              disabled={!pick || busy}
              onClick={() =>
                act(async () => {
                  await grantModel(pick, model.id, { is_default: makeDefault });
                  setPick('');
                  setMakeDefault(false);
                })
              }
            >
              Add
            </Button>
          </div>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <div className="modal__actions">
          <Button onClick={onClose}>Done</Button>
        </div>
      </div>
    </Modal>
  );
}
