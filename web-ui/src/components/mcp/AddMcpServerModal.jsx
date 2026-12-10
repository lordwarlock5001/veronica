import { useState } from 'react';
import Modal from '../common/Modal';
import Button from '../common/Button';
import FormField from '../auth/FormField';

export default function AddMcpServerModal({ onAdd, onClose }) {
  const [form, setForm] = useState({ name: '', url: '' });
  const [errors, setErrors] = useState({});

  const update = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const next = {};
    if (!form.name.trim()) next.name = 'Give the server a name.';
    if (!/^(https?|stdio|wss?):\/\/\S+$/.test(form.url.trim())) {
      next.url = 'Enter an address starting with http://, https://, ws:// or stdio://';
    }
    setErrors(next);
    if (Object.keys(next).length) return;
    onAdd(form);
    onClose();
  };

  return (
    <Modal title="Add MCP server" onClose={onClose}>
      <form className="modal__form" onSubmit={handleSubmit} noValidate>
        <FormField label="Name" placeholder="Jira" value={form.name} onChange={update('name')} error={errors.name} autoFocus />
        <FormField label="Server address" placeholder="http://localhost:8080/mcp" value={form.url} onChange={update('url')} error={errors.url} />
        <p className="modal__note">The server is saved to your list. Veronica doesn’t connect to MCP servers yet, so it stays unconnected for now.</p>
        <div className="modal__actions">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit">Add server</Button>
        </div>
      </form>
    </Modal>
  );
}
