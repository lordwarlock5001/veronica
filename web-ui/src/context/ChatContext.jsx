import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
import { streamChat } from '../services/chatService';
import { readJSON, writeJSON, createId } from '../services/storage';
import { DEFAULT_MODEL_ID, getModel } from '../services/mockData';

const ChatContext = createContext(null);

const SYSTEM_PROMPT = 'You are Veronica, a concise and precise coding assistant.';

function loadChats(userId) {
  const chats = readJSON(`chats.${userId}`, []);
  // A reload in the middle of a response leaves it unfinished; mark it stopped.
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
  const [chats, setChats] = useState(() => (user ? loadChats(user.id) : []));
  const [selectedModelId, setSelectedModelId] = useState(() => readJSON('model', DEFAULT_MODEL_ID));
  const [activeStream, setActiveStream] = useState(null);
  const abortRef = useRef(null);

  useEffect(() => {
    // Writing on every streamed chunk is wasteful; save once the response settles.
    if (user && !activeStream) writeJSON(`chats.${user.id}`, chats);
  }, [user, chats, activeStream]);

  useEffect(() => {
    writeJSON('model', selectedModelId);
  }, [selectedModelId]);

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
        const { source } = await streamChat({
          messages: toApiMessages(history),
          model: model.modelId,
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
    [updateMessage],
  );

  const sendMessage = useCallback(
    (text, chatId) => {
      const content = text.trim();
      if (!content || activeStream) return null;

      const model = getModel(selectedModelId);
      const now = Date.now();
      const userMessage = { id: createId('msg'), role: 'user', content, createdAt: now };
      const assistantMessage = {
        id: createId('msg'),
        role: 'assistant',
        content: '',
        status: 'pending',
        modelId: model.id,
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
    [activeStream, chats, runAssistant, selectedModelId],
  );

  const retry = useCallback(
    (chatId, messageId) => {
      if (activeStream) return;
      const chat = chats.find((c) => c.id === chatId);
      const index = chat?.messages.findIndex((m) => m.id === messageId) ?? -1;
      if (index < 0) return;

      const model = getModel(selectedModelId);
      updateMessage(chatId, messageId, () => ({ content: '', status: 'pending', error: undefined, modelId: model.id }));
      runAssistant(chatId, messageId, chat.messages.slice(0, index), model);
    },
    [activeStream, chats, runAssistant, selectedModelId, updateMessage],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const deleteChat = useCallback(
    (chatId) => {
      if (activeStream?.chatId === chatId) abortRef.current?.abort();
      setChats((prev) => prev.filter((c) => c.id !== chatId));
    },
    [activeStream],
  );

  const clearChats = useCallback(() => {
    abortRef.current?.abort();
    setChats([]);
  }, []);

  const value = useMemo(
    () => ({
      chats,
      activeStream,
      selectedModel: getModel(selectedModelId),
      setSelectedModelId,
      sendMessage,
      retry,
      stop,
      deleteChat,
      clearChats,
    }),
    [chats, activeStream, selectedModelId, sendMessage, retry, stop, deleteChat, clearChats],
  );

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}

export function useChats() {
  const context = useContext(ChatContext);
  if (!context) throw new Error('useChats must be used inside ChatProvider');
  return context;
}
