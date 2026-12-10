import { Bug, Code2, FileSearch, Server } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { SUGGESTIONS } from '../../services/mockData';

const ICONS = [Code2, FileSearch, Bug, Server];

export default function WelcomeScreen({ model, onPick }) {
  const { user } = useAuth();
  const firstName = user.name.split(' ')[0];

  return (
    <section className="welcome">
      <div className="welcome__inner">
        <h2 className="welcome__title">
          What are we building today, {firstName}?<span className="cursor" aria-hidden="true" />
        </h2>
        <p className="welcome__subtitle">
          You’re talking to {model.name} on {model.engine} ({model.environment.toLowerCase()}). Ask a question, paste code, or start from one of these.
        </p>
        <ul className="welcome__suggestions">
          {SUGGESTIONS.map((s, i) => {
            const Icon = ICONS[i % ICONS.length];
            return (
              <li key={s.title}>
                <button type="button" className="suggestion" onClick={() => onPick(s.prompt)}>
                  <Icon size={18} className="suggestion__icon" aria-hidden="true" />
                  <span className="suggestion__title">{s.title}</span>
                  <span className="suggestion__prompt">{s.prompt}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
