import { useCallback, useId, useRef, useState } from 'react';
import { Check, ChevronDown, Cloud, Laptop } from 'lucide-react';
import { MODELS } from '../../services/mockData';
import { useChats } from '../../context/ChatContext';
import { useClickOutside } from '../../hooks/useClickOutside';

const ENV_ICONS = { Local: Laptop, Production: Cloud };

export default function ModelSelector({ placement = 'up' }) {
  const { selectedModel, setSelectedModelId } = useChats();
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);
  const listId = useId();
  const close = useCallback(() => setOpen(false), []);
  useClickOutside(rootRef, close, open);

  const Icon = ENV_ICONS[selectedModel.environment];

  return (
    <div className={`model-select model-select--${placement}`} ref={rootRef}>
      <button
        type="button"
        className="model-select__trigger"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
      >
        <Icon size={15} aria-hidden="true" />
        <span>{selectedModel.label}</span>
        <ChevronDown size={14} className="model-select__chevron" aria-hidden="true" />
      </button>

      {open && (
        <ul id={listId} className="model-select__menu" role="listbox" aria-label="Choose a model">
          {MODELS.map((model) => {
            const OptionIcon = ENV_ICONS[model.environment];
            const selected = model.id === selectedModel.id;
            return (
              <li key={model.id} role="option" aria-selected={selected}>
                <button
                  type="button"
                  className={`model-select__option ${selected ? 'is-selected' : ''}`}
                  onClick={() => {
                    setSelectedModelId(model.id);
                    close();
                  }}
                >
                  <OptionIcon size={18} className="model-select__option-icon" aria-hidden="true" />
                  <span className="model-select__option-text">
                    <span className="model-select__option-label">{model.label}</span>
                    <span className="model-select__option-id">{model.modelId}</span>
                    <span className="model-select__option-desc">{model.description}</span>
                  </span>
                  {selected && <Check size={16} className="model-select__check" aria-hidden="true" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
