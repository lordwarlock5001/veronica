import { Link } from 'react-router-dom';
import { getOverview } from '../../services/adminService';
import { Notice, PageHeader, useLoad } from '../../components/admin/parts';

function Stat({ label, value, sub, to }) {
  const body = (
    <>
      <span className="stat__value">{value ?? '–'}</span>
      <span className="stat__label">{label}</span>
      {sub && <span className="stat__sub">{sub}</span>}
    </>
  );
  return to ? (
    <Link to={to} className="stat">
      {body}
    </Link>
  ) : (
    <div className="stat">{body}</div>
  );
}

export default function AdminDashboardPage() {
  const { data, error, loading } = useLoad(getOverview);
  const u = data?.users;
  const m = data?.models;

  return (
    <>
      <PageHeader title="Dashboard" description="Who can use Veronica, and which models are available to them." />
      {error && <Notice tone="error">{error}</Notice>}
      {loading && !data && <p className="admin__empty">Loading…</p>}
      {data && (
        <>
          <section className="stats" aria-label="Users">
            <Stat label="Users" value={u.total} to="/admin/users" />
            <Stat label="Active" value={u.active} sub={`${u.inactive} deactivated`} to="/admin/users" />
            <Stat label="Admins" value={u.admins} to="/admin/users" />
          </section>
          <section className="stats" aria-label="Models">
            <Stat label="Models" value={m.total} sub={`${m.active} active`} to="/admin/models" />
            <Stat label="Healthy" value={m.health.healthy ?? 0} sub={`${m.health.unhealthy ?? 0} unhealthy · ${m.health.unknown ?? 0} untested`} to="/admin/models" />
            <Stat
              label="Providers in use"
              value={Object.keys(m.by_provider).length}
              sub={Object.entries(m.by_provider).map(([p, n]) => `${p} ×${n}`).join(' · ') || 'none yet'}
              to="/admin/providers"
            />
          </section>
        </>
      )}
    </>
  );
}
