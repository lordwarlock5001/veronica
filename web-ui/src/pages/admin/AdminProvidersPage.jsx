import { getProviders } from '../../services/adminService';
import { Badge, Notice, PageHeader, useLoad } from '../../components/admin/parts';

function CredentialStatus({ credential }) {
  if (credential.mode === 'aws_chain') {
    return (
      <p className="provider__cred">
        AWS credentials on the server:{' '}
        <Badge tone={credential.aws_credentials_available ? 'success' : 'warning'}>
          {credential.aws_credentials_available ? 'found' : 'not found'}
        </Badge>
      </p>
    );
  }
  return (
    <div className="provider__cred">
      <span>API key environment variables:</span>
      <ul className="provider__env">
        {credential.env_vars.map((v) => (
          <li key={v.name}>
            <code>{v.name}</code> <Badge tone={v.configured ? 'success' : 'neutral'}>{v.configured ? 'set' : 'not set'}</Badge>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function AdminProvidersPage() {
  const { data, error, loading } = useLoad(getProviders);

  return (
    <>
      <PageHeader title="Providers" description="Where models can run. Pick a provider when you add a model." />
      <Notice>
        API keys are never entered, shown or changed here. They are environment variables on the model-orchestration server, and a
        model only names which one to use. To add or rotate a key, set it in that server’s environment and restart it.
      </Notice>
      {error && <Notice tone="error">{error}</Notice>}
      {loading && !data && <p className="admin__empty">Loading…</p>}
      <div className="providers">
        {data?.providers.map((p) => (
          <article key={p.id} className="provider">
            <h2>{p.label}</h2>
            <p>{p.description}</p>
            {p.connection_fields.length > 0 && (
              <p className="provider__fields">
                Connection:{' '}
                {p.connection_fields.map((f) => (
                  <code key={f.name}>
                    {f.name}
                    {f.required ? ' *' : ''}
                  </code>
                ))}
              </p>
            )}
            <CredentialStatus credential={p.credential} />
            <p className="provider__help">{p.credential.help}</p>
          </article>
        ))}
      </div>
    </>
  );
}
