import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
import { streamChat } from '../services/chatService';
import { readJSON, writeJSON, createId } from '../services/storage';
import {
  deleteAllConversations,
  deleteConversation,
  listConversations,
  saveConversation,
} from '../services/conversationService';
import { fetchModels, NO_MODEL } from '../services/modelService';

const ChatContext = createContext(null);

const SYSTEM_PROMPT = 'You are Veronica, a concise and precise coding assistant.';

// A reload in the middle of a response leaves it unfinished; mark it stopped.
function markInterrupted(chats) {
  return chats.map((chat) => ({
    ...chat,
    messages: chat.messages.map((m) =>
      m.status === 'pending' || m.status === 'streaming' ? { ...m, status: 'stopped' } : m,
    ),
  }));
}

function makeTitle(text) {
  const line = text.replace(/[`#*_>]/g, '').trim().split('\n')[0];
  return line.length > 52 ? `${line.slice(0, 52).trimEnd()}…` : line || 'New chat';
}

function toApiMessages(messages) {
  return [
    { role: 'system', content: SYSTEM_PROMPT },
    ...messages
      .filter((m) => m.role === 'user' || (m.content && m.status !== 'error'))
      .map(({ role, content }) => ({ role, content })),
  ];
}

export function ChatProvider({ children }) {
  const { user } = useAuth();
  const [chats, setChats] = useState([]);
  const [chatsState, setChatsState] = useState({ status: 'loading', error: null });
  const [syncError, setSyncError] = useState(null);
  const [retryTick, setRetryTick] = useState(0);
  const chatsRef = useRef(chats);
  chatsRef.current = chats;
  // chat id -> the updatedAt last stored on the server. Saves run one at a time, in order.
  const savedRef = useRef(new Map());
  const saveQueueRef = useRef(Promise.resolve());
  const [selectedModelId, setSelectedModelId] = useState(() => readJSON('model', null));
  const [models, setModels] = useState([]);
  const [modelsState, setModelsState] = useState({ status: 'loading', error: null });
  const [activeStream, setActiveStream] = useState(null);
  const abortRef = useRef(null);

  // Load this user's saved conversations from the server.
  useEffect(() => {
    if (!user) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const saved = markInterrupted(await listConversations());
        if (cancelled) return;
        saved.forEach((chat) => savedRef.current.set(chat.id, chat.updatedAt));
        // A chat started while this was loading is kept; the server copy loses on a clash.
        setChats((local) => [...local, ...saved.filter((c) => !local.some((l) => l.id === c.id))]);
        setChatsState({ status: 'ready', error: null });
      } catch (error) {
        if (!cancelled) setChatsState({ status: 'error', error: error.message });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [user]);

  // Save changed chats once no response is streaming (not on every streamed chunk).
  useEffect(() => {
    if (!user || activeStream || chatsState.status !== 'ready') return undefined;
    const changed = chats.filter((c) => savedRef.current.get(c.id) !== c.updatedAt);
    if (!changed.length) return undefined;

    let retry = null;
    changed.forEach(({ id }) => {
      saveQueueRef.current = saveQueueRef.current.then(async () => {
        const latest = chatsRef.current.find((c) => c.id === id);
        if (!latest || savedRef.current.get(id) === latest.updatedAt) return;
        try {
          await saveConversation(latest);
          savedRef.current.set(id, latest.updatedAt);
          setSyncError(null);
        } catch (error) {
          if (error.status === 401) return; // signed out; the login page takes over
          // Server or network trouble is retried; a refusal (e.g. the chat limit) would only repeat.
          const transient = error.status === 0 || error.status >= 500;
          setSyncError(`Couldn’t save your chats to the server (${error.message})${transient ? '. Retrying…' : '.'}`);
          if (transient) retry ??= setTimeout(() => setRetryTick((n) => n + 1), 5000);
        }
      });
    });
    return () => clearTimeout(retry);
  }, [user, chats, activeStream, chatsState.status, retryTick]);

  useEffect(() => {
    if (selectedModelId) writeJSON('model', selectedModelId);
  }, [selectedModelId]);

  const loadModels = useCallback(async () => {
    setModelsState({ status: 'loading', error: null });
    try {
      setModels(await fetchModels());
      setModelsState({ status: 'ready', error: null });
    } catch (error) {
      setModelsState({ status: 'error', error: error.message });
    }
  }, []);

  useEffect(() => {
    loadModels();
  }, [loadModels]);

  useEffect(() => {
    if (selectedModelId) writeJSON('model', selectedModelId);
  }, [selectedModelId]);

  // The saved choice may have been revoked or never made: fall back to the user's default model.
  const selectedModel = useMemo(
    () => models.find((m) => m.id === selectedModelId) ?? models.find((m) => m.isDefault) ?? models[0] ?? NO_MODEL,
    [models, selectedModelId],
  );

  useEffect(() => () => abortRef.current?.abort(), []);

  const updateMessage = useCallback((chatId, messageId, update) => {
    setChats((prev) =>
      prev.map((chat) =>
        chat.id !== chatId
          ? chat
          : {
              ...chat,
              updatedAt: Date.now(),
              messages: chat.messages.map((m) => (m.id === messageId ? { ...m, ...update(m) } : m)),
            },
      ),
    );
  }, []);

  const runAssistant = useCallback(
    async (chatId, assistantId, history, model) => {
      const controller = new AbortController();
      abortRef.current = controller;
      setActiveStream({ chatId, messageId: assistantId, phase: 'connecting' });

      let pending = '';
      let frame = null;
      const flush = () => {
        frame = null;
        if (!pending) return;
        const text = pending;
        pending = '';
        updateMessage(chatId, assistantId, (m) => ({ content: m.content + text, status: 'streaming' }));
      };

      try {
        if (!model.id) {
          throw new Error(
            modelsState.status === 'error'
              ? `Couldn’t load your models: ${modelsState.error}`
              : 'No model is available to your account yet. Ask an admin to grant you access to one.',
          );
        }
        const { source } = await streamChat({
          messages: toApiMessages(history),
          model: model.id,
          signal: controller.signal,
          onChunk: (text) => {
            if (!pending && frame === null) {
              setActiveStream((s) => (s?.phase === 'connecting' ? { ...s, phase: 'streaming' } : s));
            }
            pending += text;
            // Batch chunks that land within one frame into a single render.
            frame ??= requestAnimationFrame(flush);
          },
        });
        if (frame !== null) cancelAnimationFrame(frame);
        flush();
        updateMessage(chatId, assistantId, () => ({ status: 'done', source }));
      } catch (error) {
        if (frame !== null) cancelAnimationFrame(frame);
        flush();
        if (error.name === 'AbortError') {
          updateMessage(chatId, assistantId, () => ({ status: 'stopped' }));
        } else {
          updateMessage(chatId, assistantId, () => ({
            status: 'error',
            error: error.message || 'Something went wrong while generating a response.',
          }));
        }
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
        setActiveStream(null);
      }
    },
    [updateMessage, modelsState],
  );

  const sendMessage = useCallback(
    (text, chatId) => {
      const content = text.trim();
      if (!content || activeStream) return null;

      const model = selectedModel;
      const now = Date.now();
      const userMessage = { id: createId('msg'), role: 'user', content, createdAt: now };
      const assistantMessage = {
        id: createId('msg'),
        role: 'assistant',
        content: '',
        status: 'pending',
        modelId: model.id,
        modelName: model.name,
        modelRef: model.modelId,
        createdAt: now,
      };

      const existing = chatId ? chats.find((c) => c.id === chatId) : null;
      const id = existing?.id ?? createId('chat');
      const history = [...(existing?.messages ?? []), userMessage];

      setChats((prev) =>
        existing
          ? prev.map((c) =>
              c.id === id ? { ...c, updatedAt: now, messages: [...c.messages, userMessage, assistantMessage] } : c,
            )
          : [{ id, title: makeTitle(content), createdAt: now, updatedAt: now, messages: [userMessage, assistantMessage] }, ...prev],
      );

      runAssistant(id, assistantMessage.id, history, model);
      return id;
    },
    [activeStream, chats, runAssistant, selectedModel],
  );

  const retry = useCallback(
    (chatId, messageId) => {
      if (activeStream) return;
      const chat = chats.find((c) => c.id === chatId);
      const index = chat?.messages.findIndex((m) => m.id === messageId) ?? -1;
      if (index < 0) return;

      const model = selectedModel;
      updateMessage(chatId, messageId, () => ({
        content: '',
        status: 'pending',
        error: undefined,
        modelId: model.id,
        modelName: model.name,
        modelRef: model.modelId,
      }));
      runAssistant(chatId, messageId, chat.messages.slice(0, index), model);
    },
    [activeStream, chats, runAssistant, selectedModel, updateMessage],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const deleteChat = useCallback(
    (chatId) => {
      if (activeStream?.chatId === chatId) abortRef.current?.abort();
      setChats((prev) => prev.filter((c) => c.id !== chatId));
      if (savedRef.current.delete(chatId)) {
        deleteConversation(chatId).catch((error) => setSyncError(`Couldn’t delete the chat on the server (${error.message}).`));
      }
    },
    [activeStream],
  );

  const clearChats = useCallback(() => {
    abortRef.current?.abort();
    setChats([]);
    savedRef.current.clear();
    deleteAllConversations().catch((error) => setSyncError(`Couldn’t delete your chats on the server (${error.message}).`));
  }, []);

  const value = useMemo(
    () => ({
      chats,
      chatsState,
      syncError,
      activeStream,
      selectedModel,
      models,
      modelsState,
      reloadModels: loadModels,
      setSelectedModelId,
      sendMessage,
      retry,
      stop,
      deleteChat,
      clearChats,
    }),
    [chats, chatsState, syncError, activeStream, selectedModel, models, modelsState, loadModels, sendMessage, retry, stop, deleteChat, clearChats],
  );

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChats() {
  const context = useContext(ChatContext);
  if (!context) throw new Error('useChats must be used inside ChatProvider');
  return context;
}
