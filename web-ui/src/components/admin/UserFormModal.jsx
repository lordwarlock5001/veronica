import { useState } from 'react';
import Modal from '../common/Modal';
import Button from '../common/Button';
import FormField from '../auth/FormField';
import { CheckField, Notice, SelectField } from './parts';
import { createUser, updateUser } from '../../services/adminService';
import { useAuth } from '../../context/AuthContext';

export default function UserFormModal({ user, onSaved, onClose }) {
  const { user: me } = useAuth();
  const editing = Boolean(user);
  const isSelf = editing && user.id === me.id;
  const [form, setForm] = useState({
    email: user?.email ?? '',
    username: user?.username ?? '',
    full_name: user?.full_name ?? '',
    password: '',
    role: user?.role ?? 'user',
    is_active: user?.is_active ?? true,
  });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);

  const update = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
  };

  const submit = async (e) => {
    e.preventDefault();
    const next = {};
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) next.email = 'Enter a valid email address.';
    if (!/^[a-zA-Z0-9_.-]{3,32}$/.test(form.username)) next.username = '3–32 letters, numbers, dots, dashes or underscores.';
    if (!editing && form.password.length < 8) next.password = 'Use at least 8 characters.';
    setErrors(next);
    if (Object.keys(next).length) return;

    setBusy(true);
    try {
      const base = {
        email: form.email.trim().toLowerCase(),
        username: form.username,
        full_name: form.full_name.trim() || undefined,
        role: form.role,
      };
      if (editing) {
        // Only send what changed; the server refuses to let you demote or deactivate yourself.
        const changes = Object.fromEntries(
          Object.entries({ ...base, is_active: form.is_active }).filter(([k, v]) => v !== undefined && v !== (user[k] ?? '')),
        );
        await updateUser(user.id, changes);
      } else {
        await createUser({ ...base, password: form.password });
      }
      onSaved();
      onClose();
    } catch (err) {
      setFormError(err.message);
      setBusy(false);
    }
  };

  return (
    <Modal title={editing ? 'Edit user' : 'Add user'} onClose={onClose}>
      <form className="modal__form" onSubmit={submit} noValidate>
        <FormField label="Email" type="email" value={form.email} onChange={update('email')} error={errors.email} autoFocus />
        <FormField label="Username" value={form.username} onChange={update('username')} error={errors.username} />
        <FormField label="Full name" value={form.full_name} onChange={update('full_name')} />
        {!editing && (
          <FormField label="Initial password" type="password" autoComplete="new-password" value={form.password} onChange={update('password')} error={errors.password} />
        )}
        <SelectField label="Role" value={form.role} onChange={update('role')} disabled={isSelf} hint={isSelf ? 'You can’t change your own role.' : 'Admins can open this panel and manage everything.'}>
          <option value="user">User</option>
          <option value="admin">Admin</option>
        </SelectField>
        {editing && <CheckField label="Account is active (can log in)" checked={form.is_active} onChange={update('is_active')} disabled={isSelf} />}
        {formError && <Notice tone="error">{formError}</Notice>}
        <div className="modal__actions">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={busy}>
            {busy ? 'Saving…' : editing ? 'Save changes' : 'Add user'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
