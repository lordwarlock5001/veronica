import { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { PanelLeftClose, Plus, Search, Settings, X } from 'lucide-react';
import Logo from '../common/Logo';
import { IconButton } from '../common/Button';
import ChatHistory from './ChatHistory';
import UserMenu from './UserMenu';
import McpSummary from '../mcp/McpSummary';

export default function Sidebar({ onClose }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');

  return (
    <aside className="sidebar" aria-label="Chats and navigation">
      <div className="sidebar__top">
        <div className="sidebar__brand">
          <Logo />
          <IconButton label="Close sidebar" className="sidebar__close" onClick={onClose}>
            <PanelLeftClose size={18} />
          </IconButton>
        </div>

        <button type="button" className="sidebar__new" onClick={() => navigate('/')}>
          <Plus size={18} />
          New chat
        </button>

        <label className="sidebar__search">
          <Search size={16} aria-hidden="true" />
          <input
            type="search"
            placeholder="Search conversations"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search conversations"
          />
          {query && (
            <button type="button" className="sidebar__search-clear" onClick={() => setQuery('')} aria-label="Clear search">
              <X size={14} />
            </button>
          )}
        </label>
      </div>

      <ChatHistory query={query} />

      <div className="sidebar__bottom">
        <McpSummary />
        <NavLink to="/settings" className="sidebar__link">
          <Settings size={18} />
          Settings
        </NavLink>
        <UserMenu />
      </div>
    </aside>
  );
}
