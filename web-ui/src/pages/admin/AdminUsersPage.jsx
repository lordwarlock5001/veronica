import { useEffect, useState } from 'react';
import { KeyRound, Pencil, Plus, Search, Trash2 } from 'lucide-react';
import Button, { IconButton } from '../../components/common/Button';
import { Badge, ConfirmModal, Notice, PageHeader, formatDate, useLoad } from '../../components/admin/parts';
import UserFormModal from '../../components/admin/UserFormModal';
import UserAccessModal from '../../components/admin/UserAccessModal';
import { deleteUser, listUsers } from '../../services/adminService';
import { useAuth } from '../../context/AuthContext';

const PAGE_SIZE = 15;

export default function AdminUsersPage() {
  const { user: me } = useAuth();
  const [search, setSearch] = useState('');
  const [query, setQuery] = useState('');
  const [role, setRole] = useState('');
  const [page, setPage] = useState(0);
  const [modal, setModal] = useState(null); // {type: 'form' | 'access' | 'delete', user?}

  // Wait for a pause in typing before asking the server.
  useEffect(() => {
    const t = setTimeout(() => {
      setQuery(search.trim());
      setPage(0);
    }, 250);
    return () => clearTimeout(t);
  }, [search]);

  const { data, error, loading, reload } = useLoad(
    () => listUsers({ search: query, role, skip: page * PAGE_SIZE, limit: PAGE_SIZE }),
    [query, role, page],
  );
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <>
      <PageHeader
        title="Users"
        description="Everyone with an account. Change roles, deactivate accounts, and choose which models each person can use."
        actions={
          <Button onClick={() => setModal({ type: 'form' })}>
            <Plus size={16} /> Add user
          </Button>
        }
      />

      <div className="toolbar">
        <label className="toolbar__search">
          <Search size={16} aria-hidden="true" />
          <input type="search" placeholder="Search name, email or username" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search users" />
        </label>
        <select className="field__input toolbar__select" value={role} onChange={(e) => { setRole(e.target.value); setPage(0); }} aria-label="Filter by role">
          <option value="">All roles</option>
          <option value="admin">Admins</option>
          <option value="user">Users</option>
        </select>
      </div>

      {error && <Notice tone="error">{error}</Notice>}

      <div className="table-wrap" aria-busy={loading}>
        <table className="table">
          <thead>
            <tr>
              <th>User</th>
              <th>Role</th>
              <th>Status</th>
              <th>Created</th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {data?.items.map((u) => (
              <tr key={u.id}>
                <td>
                  <strong>{u.full_name || u.username}</strong>
                  {u.id === me.id && <Badge tone="accent">you</Badge>}
                  <span className="table__sub">
                    {u.email} · @{u.username}
                  </span>
                </td>
                <td>
                  <Badge tone={u.role === 'admin' ? 'accent' : 'neutral'}>{u.role}</Badge>
                </td>
                <td>
                  <Badge tone={u.is_active ? 'success' : 'warning'}>{u.is_active ? 'active' : 'deactivated'}</Badge>
                </td>
                <td>{formatDate(u.created_at)}</td>
                <td className="table__actions">
                  <IconButton label={`Models for ${u.username}`} onClick={() => setModal({ type: 'access', user: u })}>
                    <KeyRound size={16} />
                  </IconButton>
                  <IconButton label={`Edit ${u.username}`} onClick={() => setModal({ type: 'form', user: u })}>
                    <Pencil size={16} />
                  </IconButton>
                  <IconButton label={`Delete ${u.username}`} disabled={u.id === me.id} onClick={() => setModal({ type: 'delete', user: u })}>
                    <Trash2 size={16} />
                  </IconButton>
                </td>
              </tr>
            ))}
            {data?.items.length === 0 && (
              <tr>
                <td colSpan={5} className="admin__empty">
                  No users match.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="pager">
        <span>{total} {total === 1 ? 'user' : 'users'}</span>
        <Button variant="ghost" size="sm" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
          Previous
        </Button>
        <span>
          Page {page + 1} of {pages}
        </span>
        <Button variant="ghost" size="sm" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
          Next
        </Button>
      </div>

      {modal?.type === 'form' && <UserFormModal user={modal.user} onSaved={reload} onClose={() => setModal(null)} />}
      {modal?.type === 'access' && <UserAccessModal user={modal.user} onClose={() => setModal(null)} />}
      {modal?.type === 'delete' && (
        <ConfirmModal
          title="Delete user"
          message={`Delete ${modal.user.email}? Their account and model access are removed. Chats saved in their browser are not affected. This can’t be undone.`}
          onConfirm={async () => {
            await deleteUser(modal.user.id);
            reload();
          }}
          onClose={() => setModal(null)}
        />
      )}
    </>
  );
}
