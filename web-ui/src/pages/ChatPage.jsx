import { Navigate, useNavigate, useOutletContext, useParams } from 'react-router-dom';
import ChatHeader from '../components/chat/ChatHeader';
import ChatInput from '../components/chat/ChatInput';
import MessageList from '../components/chat/MessageList';
import WelcomeScreen from '../components/chat/WelcomeScreen';
import { useChats } from '../context/ChatContext';

export default function ChatPage() {
  const { chatId } = useParams();
  const navigate = useNavigate();
  const { openSidebar } = useOutletContext();
  const { chats, chatsState, syncError, sendMessage, stop, activeStream, selectedModel } = useChats();
  const chat = chatId ? chats.find((c) => c.id === chatId) : null;

  // After a reload the chat isn't known until the server has answered.
  if (chatId && !chat && chatsState.status === 'loading') return <div className="chat" aria-busy="true" />;
  if (chatId && !chat) return <Navigate to="/" replace />;

  const handleSend = (text) => {
    const id = sendMessage(text, chat?.id);
    if (id && !chat) navigate(`/c/${id}`);
  };

  const stream = activeStream && activeStream.chatId === chat?.id ? activeStream : null;

  return (
    <div className="chat">
      <ChatHeader title={chat?.title ?? 'New chat'} model={selectedModel} stream={stream} onMenu={openSidebar} notice={syncError ?? (chatsState.status === 'error' ? `Couldn’t load your saved chats: ${chatsState.error}` : null)} />
      {chat ? <MessageList chat={chat} /> : <WelcomeScreen model={selectedModel} onPick={handleSend} />}
      <ChatInput onSend={handleSend} onStop={stop} isStreaming={Boolean(activeStream)} autoFocusKey={chatId ?? 'new'} />
    </div>
  );
}
