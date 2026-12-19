import { useCallback, useId, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Cloud, Laptop } from 'lucide-react';
import { useChats } from '../../context/ChatContext';
import { useClickOutside } from '../../hooks/useClickOutside';
import { groupModelsByProvider } from '../../services/modelService';

const ENV_ICONS = { Local: Laptop, Production: Cloud };

export default function ModelSelector({ placement = 'up' }) {
  const { selectedModel, models, modelsState, reloadModels, setSelectedModelId } = useChats();
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);
  const listId = useId();
  const close = useCallback(() => setOpen(false), []);
  useClickOutside(rootRef, close, open);

  const groups = useMemo(() => groupModelsByProvider(models), [models]);
  const Icon = ENV_ICONS[selectedModel.environment] ?? Laptop;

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
        <span>{modelsState.status === 'loading' ? 'Loading models…' : selectedModel.label}</span>
        <ChevronDown size={14} className="model-select__chevron" aria-hidden="true" />
      </button>

      {open && (
        <ul id={listId} className="model-select__menu" role="listbox" aria-label="Choose a model">
          {models.length === 0 && (
            <li role="presentation">
              <p className="model-select__option-desc" style={{ padding: '12px 14px' }}>
                {modelsState.status === 'error' ? `Couldn’t load models: ${modelsState.error}` : 'No models are assigned to your account yet.'}{' '}
                {modelsState.status !== 'loading' && (
                  <button type="button" className="link-btn" onClick={reloadModels}>
                    Retry
                  </button>
                )}
              </p>
            </li>
          )}
          {groups.map((group) => (
            <li key={group.id} role="presentation">
              <ul role="group" aria-labelledby={`${listId}-${group.id}`} className="model-select__group">
                <li role="presentation" id={`${listId}-${group.id}`} className="model-select__group-title">
                  {group.label}
                </li>
                {group.models.map((model) => {
                  const OptionIcon = ENV_ICONS[model.environment] ?? Laptop;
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
                          <span className="model-select__option-desc">{model.environment}</span>
                        </span>
                        {selected && <Check size={16} className="model-select__check" aria-hidden="true" />}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
