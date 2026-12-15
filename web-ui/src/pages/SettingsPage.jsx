import { useEffect } from 'react';
import { useLocation, useNavigate, useOutletContext } from 'react-router-dom';
import { Menu } from 'lucide-react';
import Button, { IconButton } from '../components/common/Button';
import ModelSelector from '../components/chat/ModelSelector';
import McpPanel from '../components/mcp/McpPanel';
import { useAuth } from '../context/AuthContext';
import { useChats } from '../context/ChatContext';

function SettingsSection({ id, title, description, children }) {
  return (
    <section className="settings__section" id={id} aria-labelledby={`${id}-title`}>
      <div className="settings__section-head">
        <h2 id={`${id}-title`}>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      <div className="settings__section-body">{children}</div>
    </section>
  );
}

export default function SettingsPage() {
  const { openSidebar } = useOutletContext();
  const { user, logout } = useAuth();
  const { chats, clearChats } = useChats();
  const navigate = useNavigate();
  const { hash } = useLocation();

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash]);

  return (
    <div className="settings">
      <header className="chat-header">
        <IconButton label="Open sidebar" className="chat-header__menu" onClick={openSidebar}>
          <Menu size={20} />
        </IconButton>
        <h1 className="chat-header__title">Settings</h1>
      </header>

      <div className="settings__scroll">
        <div className="settings__inner">
          <SettingsSection id="profile" title="Profile">
            <dl className="settings__details">
              <div>
                <dt>Name</dt>
                <dd>{user.name}</dd>
              </div>
              <div>
                <dt>Email</dt>
                <dd>{user.email}</dd>
              </div>
            </dl>
          </SettingsSection>

          <SettingsSection id="model" title="Model" description="Used for new messages. You can also switch from the message box.">
            <ModelSelector placement="down" />
          </SettingsSection>

          <SettingsSection
            id="mcp"
            title="MCP servers"
            description="MCP servers give Veronica tools and context beyond the model, like your repositories and docs. This list is sample data for now."
          >
            <McpPanel />
          </SettingsSection>

          <SettingsSection id="data" title="Data" description="Your chats are saved to your account on the Veronica server, so they follow you to other browsers. Only you can read them.">
            <div className="settings__row">
              <span>
                {chats.length} {chats.length === 1 ? 'conversation' : 'conversations'} saved
              </span>
              <Button
                variant="danger"
                size="sm"
                disabled={!chats.length}
                onClick={() => {
                  if (window.confirm('Delete all conversations? This can’t be undone.')) clearChats();
                }}
              >
                Delete all chats
              </Button>
            </div>
            <div className="settings__row">
              <span>Signed in as {user.email}</span>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  logout();
                  navigate('/login', { replace: true });
                }}
              >
                Log out
              </Button>
            </div>
          </SettingsSection>
        </div>
      </div>
    </div>
  );
}
