import { useMemo } from 'react';
import { NavLink, useNavigate, useParams } from 'react-router-dom';
import { MessageSquare, Trash2 } from 'lucide-react';
import { useChats } from '../../context/ChatContext';

const DAY = 24 * 60 * 60 * 1000;

function groupLabel(timestamp) {
  const startOfToday = new Date().setHours(0, 0, 0, 0);
  if (timestamp >= startOfToday) return 'Today';
  if (timestamp >= startOfToday - DAY) return 'Yesterday';
  if (timestamp >= startOfToday - 7 * DAY) return 'Previous 7 days';
  return 'Older';
}

function matches(chat, query) {
  const q = query.toLowerCase();
  return chat.title.toLowerCase().includes(q) || chat.messages.some((m) => m.content.toLowerCase().includes(q));
}

export default function ChatHistory({ query }) {
  const { chats, deleteChat, activeStream } = useChats();
  const { chatId } = useParams();
  const navigate = useNavigate();
  const trimmed = query.trim();

  const groups = useMemo(() => {
    const sorted = [...chats].sort((a, b) => b.updatedAt - a.updatedAt);
    if (trimmed) {
      const results = sorted.filter((c) => matches(c, trimmed));
      return results.length ? [{ label: `${results.length} ${results.length === 1 ? 'result' : 'results'}`, chats: results }] : [];
    }
    const byLabel = new Map();
    for (const chat of sorted) {
      const label = groupLabel(chat.updatedAt);
      if (!byLabel.has(label)) byLabel.set(label, []);
      byLabel.get(label).push(chat);
    }
    return [...byLabel].map(([label, list]) => ({ label, chats: list }));
  }, [chats, trimmed]);

  const handleDelete = (chat) => {
    if (!window.confirm(`Delete “${chat.title}”? This can’t be undone.`)) return;
    deleteChat(chat.id);
    if (chat.id === chatId) navigate('/');
  };

  if (!groups.length) {
    return (
      <nav className="history history--empty" aria-label="Chat history">
        <p>{trimmed ? `No conversations match “${trimmed}”.` : 'Your conversations will appear here.'}</p>
      </nav>
    );
  }

  return (
    <nav className="history" aria-label="Chat history">
      {groups.map((group) => (
        <section key={group.label} className="history__group">
          <h3 className="history__label">{group.label}</h3>
          <ul>
            {group.chats.map((chat) => (
              <li key={chat.id} className="history__item">
                <NavLink to={`/c/${chat.id}`} className="history__link" title={chat.title}>
                  <MessageSquare size={15} aria-hidden="true" />
                  <span className="history__title">{chat.title}</span>
                  {activeStream?.chatId === chat.id && <span className="history__live" aria-label="Generating" />}
                </NavLink>
                <button type="button" className="history__delete" onClick={() => handleDelete(chat)} aria-label={`Delete ${chat.title}`}>
                  <Trash2 size={14} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </nav>
  );
}
