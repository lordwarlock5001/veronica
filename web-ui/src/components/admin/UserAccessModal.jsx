import { useState } from 'react';
import Modal from '../common/Modal';
import Button from '../common/Button';
import { Badge, CheckField, Notice, SelectField, useLoad } from './parts';
import { grantModel, listModels, listUserModels, revokeModel } from '../../services/adminService';

export default function UserAccessModal({ user, onClose }) {
  const granted = useLoad(() => listUserModels(user.id), [user.id]);
  const all = useLoad(listModels);
  const [pick, setPick] = useState('');
  const [makeDefault, setMakeDefault] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const grantedIds = new Set((granted.data ?? []).map((m) => m.id));
  const available = (all.data ?? []).filter((m) => m.is_active && !grantedIds.has(m.id));

  const act = async (fn) => {
    setBusy(true);
    setError('');
    try {
      await fn();
      await granted.reload();
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  };

  return (
    <Modal title={`Models for ${user.full_name || user.username}`} onClose={onClose}>
      <div className="modal__form">
        <p className="modal__note">A user can only chat with models listed here. Admins can use every model.</p>
        {(granted.error || all.error) && <Notice tone="error">{granted.error || all.error}</Notice>}
        <ul className="access-list">
          {(granted.data ?? []).map((m) => (
            <li key={m.id}>
              <span>
                {m.name} <code>{m.model_id}</code> {m.is_default && <Badge tone="accent">default</Badge>}
              </span>
              <Button variant="ghost" size="sm" disabled={busy} onClick={() => act(() => revokeModel(user.id, m.id))}>
                Remove
              </Button>
            </li>
          ))}
          {granted.data?.length === 0 && <li className="admin__empty">No models yet.</li>}
        </ul>
        {available.length > 0 && (
          <div className="access-add">
            <SelectField label="Give access to" value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">Choose a model…</option>
              {available.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.provider})
                </option>
              ))}
            </SelectField>
            <CheckField label="Use as their default" checked={makeDefault} onChange={(e) => setMakeDefault(e.target.checked)} />
            <Button
              disabled={!pick || busy}
              onClick={() =>
                act(async () => {
                  await grantModel(user.id, pick, { is_default: makeDefault });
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
