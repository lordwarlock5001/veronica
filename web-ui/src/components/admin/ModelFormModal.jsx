import { useMemo, useState } from 'react';
import Modal from '../common/Modal';
import Button from '../common/Button';
import FormField from '../auth/FormField';
import { Badge, CheckField, Notice, SelectField } from './parts';
import { createModel, updateModel } from '../../services/adminService';

const ENVIRONMENTS = [
  ['local', 'Local'],
  ['dev', 'Development'],
  ['staging', 'Staging'],
  ['prod', 'Production'],
];

function defaultsFor(provider, current = {}) {
  return Object.fromEntries(provider.connection_fields.map((f) => [f.name, current[f.name] ?? f.default ?? '']));
}

const numberOrUndefined = (text) => (text === '' ? undefined : Number(text));

export default function ModelFormModal({ model, providers, onSaved, onClose }) {
  const editing = Boolean(model);
  const [providerId, setProviderId] = useState(model?.provider ?? providers[0]?.id ?? '');
  const provider = providers.find((p) => p.id === providerId);
  const [form, setForm] = useState({
    id: '',
    name: model?.name ?? '',
    model_id: model?.model_id ?? '',
    environment: model?.environment ?? 'local',
    is_active: model?.is_active ?? true,
    credential: model?.credential_ref?.type === 'env' ? model.credential_ref.name : '',
    temperature: model?.parameters?.temperature ?? '',
    top_p: model?.parameters?.top_p ?? '',
    max_tokens: model?.parameters?.max_tokens ?? '',
  });
  const [connection, setConnection] = useState(() => (provider ? defaultsFor(provider, model?.connection) : {}));
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);

  // A credential type this panel can't edit (set up through the API) would be lost on save.
  const foreignCredential = model?.credential_ref && model.credential_ref.type !== 'env';
  const credential = provider?.credential;
  const selectedEnv = useMemo(() => credential?.env_vars.find((v) => v.name === form.credential), [credential, form.credential]);

  const update = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
  };

  const changeProvider = (id) => {
    const next = providers.find((p) => p.id === id);
    setProviderId(id);
    setConnection(defaultsFor(next));
    setForm((f) => ({ ...f, credential: '' }));
  };

  const submit = async (e) => {
    e.preventDefault();
    const next = {};
    if (!form.name.trim()) next.name = 'Give the model a name.';
    if (!form.model_id.trim()) next.model_id = 'Enter the model’s identifier at the provider.';
    if (!editing && form.id && !/^[a-zA-Z0-9_.-]{3,64}$/.test(form.id)) next.id = '3–64 letters, numbers, dots, dashes or underscores.';
    provider.connection_fields.forEach((f) => {
      if (f.required && !String(connection[f.name] ?? '').trim()) next[`conn_${f.name}`] = `${f.label} is required.`;
    });
    setErrors(next);
    if (Object.keys(next).length) return;

    // Keep parameters this form doesn't edit (e.g. context_window), then apply the ones it does.
    const parameters = { ...(model?.parameters ?? {}) };
    for (const key of ['temperature', 'top_p', 'max_tokens']) {
      const value = numberOrUndefined(form[key]);
      if (value === undefined) delete parameters[key];
      else parameters[key] = value;
    }
    const body = {
      name: form.name.trim(),
      provider: providerId,
      model_id: form.model_id.trim(),
      environment: form.environment,
      connection: Object.fromEntries(Object.entries(connection).filter(([, v]) => String(v).trim() !== '')),
      credential_ref: form.credential ? { type: 'env', name: form.credential } : undefined,
      parameters,
      capabilities: model?.capabilities,
      pricing: model?.pricing ?? undefined,
      visibility: model?.visibility,
      owner_id: model?.owner_id ?? undefined,
      is_active: form.is_active,
    };

    setBusy(true);
    try {
      if (editing) await updateModel(model.id, body);
      else await createModel({ ...body, id: form.id || undefined });
      onSaved();
      onClose();
    } catch (err) {
      setFormError(err.message);
      setBusy(false);
    }
  };

  return (
    <Modal title={editing ? `Edit ${model.name}` : 'Add model'} onClose={onClose}>
      <form className="modal__form" onSubmit={submit} noValidate>
        <SelectField label="Provider" value={providerId} onChange={(e) => changeProvider(e.target.value)} disabled={editing} hint={provider?.description}>
          {providers.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </SelectField>
        <FormField label="Display name" placeholder="Qwen Coder 7B" value={form.name} onChange={update('name')} error={errors.name} autoFocus />
        <FormField label="Model identifier" placeholder="llama3:8b" value={form.model_id} onChange={update('model_id')} error={errors.model_id} />
        {!editing && <FormField label="Config id (optional)" placeholder="generated if empty" value={form.id} onChange={update('id')} error={errors.id} />}
        <SelectField label="Environment" value={form.environment} onChange={update('environment')}>
          {ENVIRONMENTS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>

        {provider?.connection_fields.map((f) => (
          <FormField
            key={f.name}
            label={`${f.label}${f.required ? '' : ' (optional)'}`}
            value={connection[f.name] ?? ''}
            placeholder={f.default ?? ''}
            onChange={(e) => {
              setConnection((c) => ({ ...c, [f.name]: e.target.value }));
              setErrors((errs) => ({ ...errs, [`conn_${f.name}`]: undefined }));
            }}
            error={errors[`conn_${f.name}`]}
          />
        ))}

        {credential?.mode === 'optional_env' && (
          <SelectField
            label="API key (environment variable)"
            value={form.credential}
            onChange={update('credential')}
            hint={credential.help}
          >
            <option value="">None / server default</option>
            {credential.env_vars.map((v) => (
              <option key={v.name} value={v.name}>
                {v.name} ({v.configured ? 'set on server' : 'not set'})
              </option>
            ))}
          </SelectField>
        )}
        {selectedEnv && !selectedEnv.configured && (
          <Notice tone="warning">
            {selectedEnv.name} is not set on the model server, so this model will fail until it is. Set it in the server’s environment and restart it.
          </Notice>
        )}
        {credential?.mode === 'aws_chain' && (
          <Notice tone={credential.aws_credentials_available ? 'info' : 'warning'}>
            {credential.help} AWS credentials on the server: {credential.aws_credentials_available ? 'found' : 'not found'}.
          </Notice>
        )}
        {foreignCredential && (
          <Notice tone="warning">
            This model uses a <Badge>{model.credential_ref.type}</Badge> credential reference that can’t be edited here. Change it through the model API.
          </Notice>
        )}

        <div className="form-row">
          <FormField label="Temperature" type="number" step="0.1" min="0" max="2" value={form.temperature} onChange={update('temperature')} />
          <FormField label="Top p" type="number" step="0.05" min="0" max="1" value={form.top_p} onChange={update('top_p')} />
          <FormField label="Max tokens" type="number" min="1" value={form.max_tokens} onChange={update('max_tokens')} />
        </div>
        <CheckField label="Active (users can chat with it)" checked={form.is_active} onChange={update('is_active')} />

        <p className="modal__note">API keys can’t be entered here. They stay in the server’s environment.</p>
        {formError && <Notice tone="error">{formError}</Notice>}
        <div className="modal__actions">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy || foreignCredential}>
            {busy ? 'Saving…' : editing ? 'Save changes' : 'Add model'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
