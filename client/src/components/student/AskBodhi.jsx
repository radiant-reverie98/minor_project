import Discover from './Discover'
import { X, Paperclip, Mic, History, Square, ArrowUpRight, CalendarDays, BookOpenText, Compass } from 'lucide-react'
import React, { useCallback, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import AgentWorkspace from './AgentWorkspace';
import { createSpeechPlayback } from './speechPlayback.mjs';
import { Send, Sparkles, FileText, UserCheck, Loader2, AlertCircle, Trash2, Pencil } from 'lucide-react';

const SLOTS_PER_PAGE = 5;
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

function getToken() {
  // Use the key your login page currently writes. The fallbacks support common setups.
  return (
    localStorage.getItem('access_token') ||
    localStorage.getItem('token') ||
    localStorage.getItem('accessToken')
  );
}

function formatTime(value) {
  if (!value) return 'Just now';
  return new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export default function AskBodhi() {
  const composer = useRef(null);
  const [chatId, setChatId] = useState(null);
  const [messages, setMessages] = useState([]);
  const thread = useRef(null);
  useEffect(()=>{if(thread.current)thread.current.scrollTop=thread.current.scrollHeight},[messages]);
  const [input, setInput] = useState('');
  const [attachment, setAttachment] = useState(null);
  const [readingFile, setReadingFile] = useState(false);
  const [listening, setListening] = useState(false);
  const [speechState, setSpeechState] = useState(null);
  const [error, setError] = useState('');
  const speechRef = useRef(null);
  const recognitionRef = useRef(null);
  const uploadRef = useRef(null);
  useEffect(() => {
    speechRef.current = createSpeechPlayback(window, setSpeechState, setError);
    return () => { recognitionRef.current?.abort(); speechRef.current?.stop(); };
  }, []);
  useEffect(() => { speechRef.current?.stop(); }, [chatId]);
  const [loading, setLoading] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const [chatList, setChatList] = useState([]);
  const [chatMenuOpen, setChatMenuOpen] = useState(false);
  const historyMenu = useRef(null);
  useEffect(() => {
    if (!chatMenuOpen) return;
    const onPointer = event => {
      if (!historyMenu.current?.contains(event.target)) setChatMenuOpen(false);
    };
    const onKey = event => { if (event.key === 'Escape') setChatMenuOpen(false); };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [chatMenuOpen]);
  const [chatActionBusy, setChatActionBusy] = useState(false);
  const [chatDialog, setChatDialog] = useState(null);
  const [chatDialogValue, setChatDialogValue] = useState('');
  const [bookingFaculty, setBookingFaculty] = useState(null);
  const bookingDialog = useRef(null);
  useEffect(() => {
    if (bookingFaculty && !bookingDialog.current?.open) bookingDialog.current?.showModal();
  }, [bookingFaculty]);
  const [bookingSlots, setBookingSlots] = useState([]);
  const [selectedSlot, setSelectedSlot] = useState('');
  const [slotPage, setSlotPage] = useState(0);
  const totalSlotPages = Math.ceil(bookingSlots.length / SLOTS_PER_PAGE);
  const currentSlotPage = Math.min(slotPage, Math.max(0, totalSlotPages - 1));
  const slotOffset = currentSlotPage * SLOTS_PER_PAGE;
  const visibleSlots = bookingSlots.slice(slotOffset, slotOffset + SLOTS_PER_PAGE);
  const selectedBookingSlot = bookingSlots.find((slot) => String(slot.id) === selectedSlot);
  const availableDates = [...new Set(bookingSlots.map(slot => slot.slot_date))];
  const jumpToDate = date => {
    const index = bookingSlots.findIndex(slot => slot.slot_date === date);
    if (index >= 0) setSlotPage(Math.floor(index / SLOTS_PER_PAGE));
  };
  const [bookingTopic, setBookingTopic] = useState('Academic guidance');
  const [bookingBusy, setBookingBusy] = useState(false);
  const [bookingError, setBookingError] = useState('');
  const initializationPromise = useRef(null);

  const request = useCallback(async (path, options = {}) => {
    const token = getToken();
    if (!token) throw new Error('You are not logged in. Please sign in again.');

    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
        ...(options.headers || {}),
      },
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `Request failed (${response.status})`);
    }
    return data;
  }, []);

  // A database conversation is created only when the student sends their
  // first message in a new chat.
  const createConversation = useCallback(async () => {
    const chat = await request('/api/student/chats/', {
      method: 'POST',
      body: JSON.stringify({ title: 'New Conversation' }),
    });
    setChatId(chat.id);
    return chat;
  }, [request]);

  const showWelcomeMessage = () => {
    setChatId(null);
    setMessages([{
      id: 'welcome',
      sender: 'bodhi',
      text: "Hello! I'm Bodhi, your academic assistant. Ask me about university policies, course resources, exam schedules, or faculty consultations.",
      time: 'Just now',
    }]);
  };

  useEffect(() => {
    let active = true;
    setInitializing(true);
    setError('');

    // Reuse the same initialization request if React StrictMode runs this
    // effect more than once during development.
    if (!initializationPromise.current) {
      initializationPromise.current = (async () => {
        const chats = await request('/api/student/chats/');
        setChatList(Array.isArray(chats) ? chats : []);

        if (Array.isArray(chats) && chats.length > 0) {
          // The API returns chats newest-first, so restore the latest one.
          const latestChat = chats[0];
          const savedMessages = await request(`/api/student/chats/${latestChat.id}/messages`);
          const restoredMessages = savedMessages.map((item) => ({
            id: item.id,
            sender: item.role === 'user' ? 'user' : 'bodhi',
            text: item.content,
            time: formatTime(item.created_at),
            metadata: item.message_metadata,
          }));

          return {
            chatId: latestChat.id,
            messages: restoredMessages.length ? restoredMessages : [{
              id: 'welcome',
              sender: 'bodhi',
              text: "Hello! I'm Bodhi, your academic assistant. Ask me about university policies, course resources, exam schedules, or faculty consultations.",
              time: 'Just now',
            }],
          };
        }

        // No saved chats: show a local welcome screen without creating a
        // database record. The record is created on the first sent message.
        return {
          chatId: null,
          messages: [{
            id: 'welcome',
            sender: 'bodhi',
            text: "Hello! I'm Bodhi, your academic assistant. Ask me about university policies, course resources, exam schedules, or faculty consultations.",
            time: 'Just now',
          }],
        };
      })();
    }

    initializationPromise.current
      .then(({ chatId: restoredChatId, messages: restoredMessages }) => {
        if (!active) return;
        setChatId(restoredChatId);
        setMessages(restoredMessages);
      })
      .catch((err) => {
        if (active) setError(err.message || 'Could not load your conversations.');
      })
      .finally(() => {
        if (active) setInitializing(false);
      });

    return () => { active = false; };
  }, [request]);

  const refreshChatList = async () => {
    const chats = await request('/api/student/chats/');
    setChatList(Array.isArray(chats) ? chats : []);
    return Array.isArray(chats) ? chats : [];
  };

  const openChat = async (chat) => {
    if (!chat?.id || loading) return;
    setChatMenuOpen(false);
    setError('');
    setInitializing(true);
    try {
      const savedMessages = await request(`/api/student/chats/${chat.id}/messages`);
      setChatId(chat.id);
      setMessages(savedMessages.length ? savedMessages.map((item) => ({
        id: item.id,
        sender: item.role === 'user' ? 'user' : 'bodhi',
        text: item.content,
        time: formatTime(item.created_at),
        metadata: item.message_metadata,
      })) : [{
        id: 'welcome', sender: 'bodhi',
        text: "Hello! I'm Bodhi, your academic assistant. Ask me about university policies, course resources, exam schedules, or faculty consultations.",
        time: 'Just now',
      }]);
    } catch (err) {
      setError(err.message);
    } finally {
      setInitializing(false);
    }
  };

  const renameChat = (event, chat) => {
    event.stopPropagation();
    if (!chat?.id || chatActionBusy) return;
    setChatDialogValue(chat.title || 'New Conversation');
    setChatDialog({ type: 'rename', chat });
  };

  const hideChat = (event, chat) => {
    event.stopPropagation();
    if (!chat?.id || chatActionBusy) return;
    setChatDialog({ type: 'delete', chat });
  };

  const hideAllChats = () => {
    if (chatActionBusy || loading || chatList.length === 0) return;
    setChatDialog({ type: 'deleteAll' });
  };

  const closeChatDialog = () => {
    if (chatActionBusy) return;
    setChatDialog(null);
    setChatDialogValue('');
  };

  const confirmChatDialog = async () => {
    if (!chatDialog || chatActionBusy) return;

    if (chatDialog.type === 'rename') {
      const title = chatDialogValue.trim();
      if (!title) {
        setError('Please enter a conversation name.');
        return;
      }
      if (title.length > 255) {
        setError('The conversation name must be 255 characters or fewer.');
        return;
      }
      const chat = chatDialog.chat;
      if (title === (chat.title || 'New Conversation')) {
        closeChatDialog();
        return;
      }

      setChatActionBusy(true);
      setError('');
      try {
        const updatedChat = await request(`/api/student/chats/${chat.id}`, {
          method: 'PATCH',
          body: JSON.stringify({ title }),
        });
        setChatList((previous) => previous.map((item) =>
          item.id === chat.id ? { ...item, ...updatedChat } : item
        ));
        setChatDialog(null);
        setChatDialogValue('');
      } catch (err) {
        setError(err.message || 'Could not rename this conversation.');
      } finally {
        setChatActionBusy(false);
      }
      return;
    }

    setChatActionBusy(true);
    setError('');
    try {
      if (chatDialog.type === 'delete') {
        const chat = chatDialog.chat;
        await request(`/api/student/chats/${chat.id}`, { method: 'DELETE' });
        const remainingChats = await refreshChatList();
        setChatDialog(null);
        if (chatId === chat.id) {
          if (remainingChats.length) {
            await openChat(remainingChats[0]);
          } else {
            showWelcomeMessage();
          }
        }
      } else if (chatDialog.type === 'deleteAll') {
        await request('/api/student/chats/', { method: 'DELETE' });
        setChatList([]);
        showWelcomeMessage();
        setChatDialog(null);
      }
      setChatDialogValue('');
    } catch (err) {
      setError(err.message || 'Could not complete this conversation action.');
    } finally {
      setChatActionBusy(false);
    }
  };

  const pickDocument = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    const kind = /\.pdf$/i.test(file.name) ? 'pdf' : /\.(txt|md)$/i.test(file.name) ? 'text' : '';
    if (!kind || file.size > 2 * 1024 * 1024 || !file.size) {
      setError('Choose a PDF, TXT or Markdown file up to 2 MB.');
      return;
    }
    setReadingFile(true);
    try {
      const data = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(',')[1]);
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      setAttachment({ kind, data, name: file.name });
    } catch { setError('Could not read the file.'); }
    finally { setReadingFile(false); }
  };

  const dictate = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) { setError('Voice dictation is not supported by this browser.'); return; }
    if (listening) { recognitionRef.current?.stop(); return; }
    const recognition = new SpeechRecognition();
    recognitionRef.current = recognition;
    recognition.lang = 'en-IN';
    recognition.interimResults = false;
    recognition.onresult = (e) => setInput((previous) => (previous + ' ' + e.results[0][0].transcript).trim());
    recognition.onerror = () => { setError('Voice dictation could not start. Check microphone permissions.'); setListening(false); };
    recognition.onend = () => setListening(false);
    try { recognition.start(); setListening(true); }
    catch { setError('Could not start voice dictation.'); }
  };

  const speak = (message) => {
    setError('');
    speechRef.current?.play(message.id, message.text);
  };

  const handleSend = async (event) => {
    event.preventDefault();
    const content = input.trim();
    if (!content || loading || initializing || readingFile || listening) return;

    setError('');
    setInput('');
    setLoading(true);

    const temporaryId = `temp-${Date.now()}`;
    setMessages((previous) => [
      ...previous,
      { id: temporaryId, sender: 'user', text: content, time: 'Just now' },
    ]);

    let activeChatId = chatId;
    let newlyCreatedChat = false;

    try {
      // Start a new database conversation only when the first message is sent.
      if (!activeChatId) {
        const newChat = await createConversation();
        activeChatId = newChat.id;
        newlyCreatedChat = true;
      }

      const result = await request(`/api/student/chats/${activeChatId}/messages`, {
        method: 'POST',
        body: JSON.stringify({ content, ...(attachment ? { attachment: {kind: attachment.kind, data: attachment.data} } : {}) }),
      });

      setMessages((previous) => [
        ...previous.filter((message) => message.id !== temporaryId),
        {
          id: result.user_message.id,
          sender: 'user',
          text: result.user_message.content,
          time: formatTime(result.user_message.created_at),
        },
        {
          id: result.assistant_message.id,
          sender: 'bodhi',
          text: result.assistant_message.content,
          time: formatTime(result.assistant_message.created_at),
          metadata: result.assistant_message.message_metadata,
        },
      ]);
      setAttachment(null);
      await refreshChatList();
    } catch (err) {
      // If creating a new chat succeeded but saving its first message failed,
      // hide that empty record so it does not appear as an unused conversation.
      if (newlyCreatedChat && activeChatId) {
        try {
          await request(`/api/student/chats/${activeChatId}`, { method: 'DELETE' });
          setChatId(null);
        } catch {
          // Keep the original send error visible if cleanup also fails.
        }
      }
      setMessages((previous) => previous.filter((message) => message.id !== temporaryId));
      setInput(content);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const openBooking = async (faculty, topic, preferredSlotId = '') => {
    setBookingFaculty(faculty);
    setBookingSlots([]);
    setSlotPage(0);
    setSelectedSlot('');
    setBookingTopic(topic || 'Academic guidance');
    setBookingError('');
    try {
      const slots = await request(`/api/faculty/${faculty.id}/slots`);
      setBookingSlots(slots);
      const preferredIndex = preferredSlotId ? slots.findIndex((slot) => String(slot.id) === String(preferredSlotId)) : -1;
      if (preferredIndex >= 0) {
        setSelectedSlot(String(preferredSlotId));
        setSlotPage(Math.floor(preferredIndex / SLOTS_PER_PAGE));
      }
      if (!slots.length) setBookingError('No available slots in the next 30 days.');
    } catch (err) {
      setBookingError(err.message);
    }
  };

  const submitBooking = async () => {
    if (!bookingFaculty || !selectedSlot) return;
    setBookingBusy(true);
    setBookingError('');
    try {
      await request('/api/appointments/', {
        method: 'POST',
        body: JSON.stringify({
          faculty_id: bookingFaculty.id,
          slot_id: Number(selectedSlot),
          chat_id: chatId,
          topic: bookingTopic.trim() || 'Academic guidance',
        }),
      });
      setBookingFaculty(null);
      setBookingSlots([]);
      setSelectedSlot('');
      setMessages((previous) => [...previous, {
        id: `booking-${Date.now()}`, sender: 'bodhi',
        text: `Your appointment request with ${bookingFaculty.name} has been sent. You can track its status in Meeting Center.`,
        time: 'Just now',
      }]);
    } catch (err) {
      setBookingError(err.message);
      try {
        const fresh = await request(`/api/faculty/${bookingFaculty.id}/slots`);
        setBookingSlots(fresh);
        const selectedIndex = fresh.findIndex((slot) => String(slot.id) === selectedSlot);
        if (selectedIndex >= 0) {
          setSlotPage(Math.floor(selectedIndex / SLOTS_PER_PAGE));
        } else {
          setSelectedSlot('');
          setSlotPage(0);
        }
      } catch { /* keep the original booking error */ }
    } finally {
      setBookingBusy(false);
    }
  };

  const handleNewChat = () => {
    if (loading || chatActionBusy || initializing) return;
    setChatMenuOpen(false);
    setError('');
    // This is an unsaved draft until the student sends the first message.
    showWelcomeMessage();
  };

  return (
    <div className="bodhi h-full flex flex-col bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="p-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-blue-900 text-white flex items-center justify-center">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-slate-900">Bodhi AI Assistant</h2>
            <p className="text-xs text-slate-500">Answers grounded in university knowledge</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Discover request={request} openBooking={openBooking}/><AgentWorkspace request={request} />
          <span className="px-2.5 py-1 bg-green-100 text-green-700 text-xs font-semibold rounded-full border border-green-200">
            {loading ? 'Thinking...' : 'Ready'}
          </span>
          <div className="relative" ref={historyMenu}>
            <button
              type="button"
              onClick={() => setChatMenuOpen((open) => !open)}
              disabled={initializing || chatActionBusy}
              title="View conversations"
              aria-label="View conversations"
              aria-expanded={chatMenuOpen}
              className="p-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-50"
            >
              <History className="w-4 h-4" />
            </button>
            {chatMenuOpen && (
              <>
                <div className="history-menu absolute right-0 top-full mt-2 z-30 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 bg-white shadow-xl overflow-hidden">
                  <div className="px-3 py-2.5 border-b border-slate-100 flex items-center justify-between">
                    <span className="text-sm font-semibold text-slate-800">Your conversations</span>
                    <span className="text-xs text-slate-400">{chatList.length}</span>
                  </div>
                  <button
                    type="button"
                    onClick={handleNewChat}
                    disabled={loading || initializing || chatActionBusy}
                    className="w-full px-3 py-2.5 text-left text-sm font-semibold text-blue-900 hover:bg-blue-50 border-b border-slate-100 disabled:opacity-50"
                  >
                    + New chat
                  </button>
                  <button
                    type="button"
                    onClick={hideAllChats}
                    disabled={loading || initializing || chatActionBusy || chatList.length === 0}
                    className="w-full px-3 py-2.5 text-left text-sm font-semibold text-red-600 hover:bg-red-50 border-b border-slate-100 disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-2"
                  >
                    <Trash2 className="w-4 h-4" />
                    {chatActionBusy ? 'Please wait...' : 'Delete all conversations'}
                  </button>
                  <div className="max-h-72 overflow-y-auto">
                    {chatList.length === 0 ? (
                      <p className="px-3 py-4 text-xs text-slate-500">No saved conversations yet.</p>
                    ) : chatList.map((chat) => (
                      <div key={chat.id} className={`flex items-center gap-2 px-3 py-2 border-b border-slate-50 ${chat.id === chatId ? 'bg-blue-50' : 'hover:bg-slate-50'}`}>
                        <button
                          type="button"
                          onClick={() => openChat(chat)}
                          disabled={loading || initializing || chatActionBusy}
                          className="min-w-0 flex-1 text-left disabled:opacity-50"
                        >
                          <span className="block truncate text-sm font-medium text-slate-800">{chat.title || 'New Conversation'}</span>
                          <span className="block text-[11px] text-slate-400">{formatTime(chat.updated_at)}</span>
                        </button>
                        <button
                          type="button"
                          onClick={(event) => renameChat(event, chat)}
                          disabled={chatActionBusy}
                          title="Rename conversation"
                          aria-label={`Rename ${chat.title || 'conversation'}`}
                          className="shrink-0 rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-blue-800 disabled:opacity-50"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={(event) => hideChat(event, chat)}
                          disabled={chatActionBusy}
                          title="Delete conversation from your chat list"
                          aria-label={`Delete ${chat.title || 'conversation'} from chat list`}
                          className="shrink-0 rounded-md px-2 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
                        >
                          Delete
                        </button>
                      </div>
                    ))}
                  </div>
                  <p className="px-3 py-2 text-[10px] text-slate-400 bg-slate-50">Your conversations are private and visible only to you.</p>
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <div ref={thread} className="thread flex-1 p-4 md:p-6 overflow-y-auto space-y-4 bg-slate-50/50" aria-busy={loading}>
        {initializing && <p className="skeleton" role="status">Loading your conversations…</p>}
        {!initializing && messages.length===1 && messages[0].id==='welcome' && <section className="starters">
          <div className="star"><Sparkles size={30}/></div>
          <h1>What would you like to explore?</h1>
          <p>Ask Bodhi about your studies or plan a faculty consultation.</p>
          <div className="ideas">{[[BookOpenText,'University policies','What are the placement eligibility requirements?'],[Compass,'Find a mentor','Recommend a faculty mentor for my project on '],[CalendarDays,'Plan a meeting','Show my upcoming appointments']].map(([Icon,title,prompt])=><button key={title} onClick={()=>{setInput(prompt);composer.current?.focus()}}><Icon size={21}/><strong>{title}</strong><ArrowUpRight size={15}/></button>)}</div>
        </section>}
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`${msg.id==="welcome"?"welcome":""} flex flex-col ${msg.sender === 'user' ? 'items-end' : 'items-start'}`}
          >
            <div className={`max-w-2xl p-4 rounded-2xl text-sm ${
              msg.sender === 'user'
                ? 'bg-blue-900 text-white rounded-br-none'
                : 'bg-white border border-slate-200 text-slate-800 rounded-bl-none shadow-sm'
            }`}>
              {msg.sender === 'bodhi' ? (
                <div className="bodhi-markdown leading-relaxed break-words">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      p: ({ children }) => <p className="mb-2 last:mb-0 whitespace-pre-wrap">{children}</p>,
                      strong: ({ children }) => <strong className="font-bold text-slate-900">{children}</strong>,
                      em: ({ children }) => <em>{children}</em>,
                      h1: ({ children }) => <h1 className="text-lg font-bold mt-3 mb-2">{children}</h1>,
                      h2: ({ children }) => <h2 className="text-base font-bold mt-3 mb-2">{children}</h2>,
                      h3: ({ children }) => <h3 className="text-sm font-bold mt-2 mb-1">{children}</h3>,
                      ul: ({ children }) => <ul className="list-disc pl-5 my-2 space-y-1">{children}</ul>,
                      ol: ({ children }) => <ol className="list-decimal pl-5 my-2 space-y-1">{children}</ol>,
                      li: ({ children }) => <li className="pl-1">{children}</li>,
                      blockquote: ({ children }) => <blockquote className="border-l-4 border-slate-300 pl-3 my-2 text-slate-600">{children}</blockquote>,
                      code: ({ children, className }) => (
                        <code className={`${className || ''} bg-slate-100 text-slate-800 rounded px-1 py-0.5 text-[0.9em]`}>
                          {children}
                        </code>
                      ),
                      pre: ({ children }) => <pre className="my-2 p-3 rounded-lg bg-slate-900 text-slate-100 overflow-x-auto text-xs">{children}</pre>,
                      // Model output is untrusted. Never load remote images or
                      // navigate to model-generated URLs from chat messages.
                      img: () => null,
                      a: ({ children }) => <span>{children}</span>,
                      table: ({ children }) => (
                        <div className="my-2 overflow-x-auto">
                          <table className="min-w-full border-collapse text-left text-xs">{children}</table>
                        </div>
                      ),
                      th: ({ children }) => <th className="border border-slate-200 bg-slate-100 px-2 py-1 font-semibold">{children}</th>,
                      td: ({ children }) => <td className="border border-slate-200 px-2 py-1 align-top">{children}</td>,
                      hr: () => <hr className="my-3 border-slate-200" />,
                    }}
                  >
                    {msg.text || ''}
                  </ReactMarkdown>
                </div>
              ) : (
                <p className="leading-relaxed whitespace-pre-wrap">{msg.text}</p>
              )}

              {msg.sender === 'bodhi' && <button type="button" className="mt-2 text-xs text-blue-800" aria-pressed={speechState?.id === msg.id} onClick={() => speak(msg)}>{speechState?.id === msg.id ? (speechState.status === 'starting' ? 'Starting… (click to stop)' : 'Stop listening') : 'Listen'}</button>}
              {msg.metadata?.activity?.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1">
                  {msg.metadata.activity.map((step, i) => <span key={i} className="bg-slate-100 rounded px-2 py-1 text-xs text-slate-600">
                    {({faculty_search: 'Faculty search', availability_check: 'Availability checked', knowledge_search: 'University references', academic_plan: 'Academic plan', research_search: 'Paper lookup', document_review: 'Document review', appointment_lookup: 'Your appointments'})[step]}
                  </span>)}
                </div>
              )}
              {msg.metadata?.papers?.length > 0 && (
                <div className="mt-3 space-y-2">
                  <p className="text-xs font-semibold">Research references · bibliographic metadata</p>
                  {msg.metadata.papers.map((paper, i) => <div key={i} className="border rounded-lg p-2 text-xs">
                    <a target="_blank" rel="noopener noreferrer" className="font-semibold text-blue-900 underline" href={'https://doi.org/' + encodeURI(paper.doi)}>{paper.title}</a>
                    <p className="text-slate-500">{paper.authors?.join(', ')} {paper.year || ''}</p>
                  </div>)}
                </div>
              )}
              {msg.metadata?.appointment_notices?.map((n, i) => <div key={i} className="mt-2 border rounded-lg p-2 text-xs">
                {n.faculty} · {n.date} {n.time} IST · {n.status}
              </div>)}
              {msg.metadata?.sources?.length > 0 && (
                <div className="mt-3 pt-3 border-t border-slate-100">
                  <p className="text-xs font-bold text-slate-500 mb-1.5 flex items-center gap-1">
                    <FileText className="w-3.5 h-3.5 text-blue-600" />
                    Sources
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {msg.metadata.sources.map((source, index) => (
                      <span key={`${source}-${index}`} className="px-2 py-1 bg-slate-100 text-slate-600 text-xs rounded border border-slate-200">
                        {source}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {msg.metadata?.faculty_booking?.id && (
                <div className="mt-3 p-3 bg-indigo-50 border border-indigo-200 rounded-xl">
                  <p className="text-xs font-semibold text-slate-800">
                    Appointment with {msg.metadata.faculty_booking.name}
                  </p>
                  <p className="text-xs text-slate-600 mt-1">
                    Choose an available time and send your appointment request.
                  </p>
                  <button
                    type="button"
                    onClick={() => openBooking(msg.metadata.faculty_booking, 'Academic guidance', msg.metadata.preferred_slot_id || '')}
                    className="mt-2 px-3 py-2 bg-blue-900 text-white rounded-lg text-xs font-semibold hover:bg-blue-800"
                  >
                    Choose a slot
                  </button>
                </div>
              )}

              {(['faculty_recommendation', 'booking'].includes(msg.metadata?.intent) && msg.metadata?.faculty_recommendations?.length > 0) && (
                <div className="mt-3 space-y-2">
                  <div className="flex items-center gap-2 text-blue-900 font-bold text-xs">
                    <UserCheck className="w-4 h-4" /> Recommended Faculty
                  </div>
                  {msg.metadata.faculty_recommendations.map((person) => (
                    <div key={person.id || person.name} className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-xs">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <p className="font-semibold text-slate-900">{person.name}</p>
                          <p className="text-slate-500">{person.designation || person.department || 'Faculty'}</p>
                          {person.expertise && <p className="text-slate-600 mt-1">{person.expertise}</p>}
                          {person.suggested_slot && <p className="text-green-800 mt-1 font-medium">{person.suggested_slot.date} · {person.suggested_slot.start}–{person.suggested_slot.end} IST</p>}
                        </div>
                        {person.id && <button type="button" onClick={() => openBooking(person, 'Academic guidance', person.suggested_slot?.id || '')}
                          className="shrink-0 px-3 py-2 bg-blue-900 text-white rounded-lg font-semibold hover:bg-blue-800">
                          View slots
                        </button>}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <span className="text-[10px] text-slate-400 mt-1 px-1">{msg.time}</span>
          </div>
        ))}

        {loading && (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin" />
            Bodhi is thinking...
          </div>
        )}

        {error && (
          <div className="flex items-start gap-2 text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {chatDialog && (
        <div
          className="fixed inset-0 z-[60] bg-slate-950/50 backdrop-blur-sm flex items-center justify-center p-4"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeChatDialog();
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="chat-dialog-title"
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden"
          >
            <div className="p-5">
              <div className="flex items-start gap-3">
                <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${chatDialog.type === 'rename' ? 'bg-blue-50 text-blue-800' : 'bg-red-50 text-red-600'}`}>
                  {chatDialog.type === 'rename' ? <Pencil className="w-5 h-5" /> : <Trash2 className="w-5 h-5" />}
                </div>
                <div className="min-w-0 flex-1">
                  <h3 id="chat-dialog-title" className="text-base font-bold text-slate-900">
                    {chatDialog.type === 'rename' ? 'Rename conversation' : chatDialog.type === 'deleteAll' ? 'Delete all conversations?' : 'Delete conversation?'}
                  </h3>
                  <p className="mt-1 text-sm text-slate-500">
                    {chatDialog.type === 'rename'
                      ? 'Choose a clear name so you can find this conversation later.'
                      : chatDialog.type === 'deleteAll'
                        ? 'All your conversations will be deleted and cannot be retrieved.'
                        : `“${chatDialog.chat?.title || 'New Conversation'}” will be deleted and cannot be undone`}
                  </p>
                </div>
                <button type="button" onClick={closeChatDialog} disabled={chatActionBusy} aria-label="Close dialog" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50">✕</button>
              </div>

              {chatDialog.type === 'rename' && (
                <div className="mt-4">
                  <label htmlFor="chat-rename-input" className="block text-xs font-semibold text-slate-600 mb-1.5">Conversation name</label>
                  <input
                    id="chat-rename-input"
                    autoFocus
                    value={chatDialogValue}
                    onChange={(event) => setChatDialogValue(event.target.value)}
                    onKeyDown={(event) => { if (event.key === 'Enter') confirmChatDialog(); if (event.key === 'Escape') closeChatDialog(); }}
                    maxLength={255}
                    placeholder="Enter conversation name"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-700 focus:ring-2 focus:ring-blue-900/10"
                  />
                </div>
              )}
            </div>
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-100 flex justify-end gap-2">
              <button type="button" onClick={closeChatDialog} disabled={chatActionBusy} className="px-4 py-2 rounded-lg border border-slate-200 bg-white text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50">Cancel</button>
              <button
                type="button"
                onClick={confirmChatDialog}
                disabled={chatActionBusy || (chatDialog.type === 'rename' && !chatDialogValue.trim())}
                className={`px-4 py-2 rounded-lg text-sm font-semibold text-white disabled:opacity-50 ${chatDialog.type === 'rename' ? 'bg-blue-900 hover:bg-blue-800' : 'bg-red-600 hover:bg-red-700'}`}
              >
                {chatActionBusy ? 'Please wait…' : chatDialog.type === 'rename' ? 'Save name' : 'Yes, delete'}
              </button>
            </div>
          </div>
        </div>
      )}

      {bookingFaculty && (
        <dialog ref={bookingDialog} aria-labelledby="booking-title" onCancel={event=>{event.preventDefault();if(!bookingBusy)setBookingFaculty(null)}} className="booking-dialog bg-white space-y-4">
            <div className="flex items-start justify-between">
              <div><h3 id="booking-title" className="text-xl font-bold text-slate-900">Book a consultation</h3>
                <p className="text-sm text-slate-500">With {bookingFaculty.name}</p></div>
              <button type="button" aria-label="Close booking" disabled={bookingBusy} onClick={() => setBookingFaculty(null)} className="text-slate-500 hover:text-slate-900 p-2"><X size={18}/></button>
            </div>
            <label className="block text-xs font-semibold text-slate-600">Discussion topic
              <input value={bookingTopic} onChange={(e) => setBookingTopic(e.target.value)} maxLength={200}
                className="mt-1 w-full border border-slate-200 rounded-lg px-3 py-2 text-sm" />
            </label>
            <div className="space-y-2">
              <p className="text-xs font-semibold text-slate-600">Available slots (next 30 days)</p>
              {availableDates.length > 0 && <>
                <label className="flex items-center justify-between gap-2 text-sm text-blue-900 font-semibold"><CalendarDays size={18}/>Jump to date
                  <select aria-label="Jump to available date" className="border rounded-lg p-2 min-w-0" value="" onChange={e=>jumpToDate(e.target.value)}>
                    <option value="" disabled>Available dates</option>
                    {availableDates.map(date=><option key={date} value={date}>{new Date(date+'T00:00:00').toLocaleDateString('en-IN',{weekday:'short',day:'numeric',month:'short'})}</option>)}
                  </select>
                </label>
                <div className="booking-date-strip" aria-label="Available consultation dates">
                  {availableDates.map(date => {
                    const day = new Date(date+'T00:00:00');
                    return <button key={date} type="button" aria-label={day.toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long'})} aria-pressed={visibleSlots.some(slot=>slot.slot_date===date)} onClick={()=>jumpToDate(date)}><span>{day.toLocaleDateString('en-IN',{weekday:'short'})}</span><strong>{day.getDate()}</strong><span>{day.toLocaleDateString('en-IN',{month:'short'})}</span></button>;
                  })}
                </div>
              </>}
              {visibleSlots.map((slot) => (
                <label key={slot.id} className={`booking-slot flex items-center justify-between gap-2 p-3 border rounded-lg cursor-pointer ${String(slot.id) === selectedSlot ? 'border-blue-700 bg-blue-50' : 'border-slate-200'}`}>
                  <span className="text-sm">{new Date(`${slot.slot_date}T00:00:00`).toLocaleDateString('en-IN',{weekday:'short',day:'numeric',month:'short'})} · {slot.start_time.slice(0,5)}–{slot.end_time.slice(0,5)} IST</span>
                  <input type="radio" name="booking-slot" value={slot.id} checked={String(slot.id) === selectedSlot}
                    onChange={() => setSelectedSlot(String(slot.id))} />
                </label>
              ))}
              {bookingSlots.length > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
                  <span aria-live="polite" className="text-xs text-slate-500">
                    Showing {slotOffset + 1}–{Math.min(slotOffset + SLOTS_PER_PAGE, bookingSlots.length)} of {bookingSlots.length} slots
                  </span>
                  <div className="flex items-center gap-2">
                    <button type="button" disabled={currentSlotPage === 0 || bookingBusy}
                      onClick={() => setSlotPage(currentSlotPage - 1)}
                      className="px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-medium hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed">
                      Previous
                    </button>
                    <button type="button" disabled={currentSlotPage >= totalSlotPages - 1 || bookingBusy}
                      onClick={() => setSlotPage(currentSlotPage + 1)}
                      className="px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-medium hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed">
                      Next
                    </button>
                  </div>
                </div>
              )}
              {selectedBookingSlot && (
                <p className="rounded-lg bg-blue-50 px-3 py-2 text-xs text-blue-900" aria-live="polite">
                  Selected: {new Date(`${selectedBookingSlot.slot_date}T00:00:00`).toLocaleDateString()} · {selectedBookingSlot.start_time}–{selectedBookingSlot.end_time}
                </p>
              )}
              {!bookingSlots.length && !bookingError && <p className="text-sm text-slate-500">Loading available slots…</p>}
            </div>
            {bookingError && <p className="text-sm text-red-600">{bookingError}</p>}
            <p className="text-xs text-slate-500">Your request will remain pending until the faculty member responds.</p>
            <div className="flex justify-end gap-2">
              <button type="button" disabled={bookingBusy} onClick={() => setBookingFaculty(null)} className="px-4 py-2 border rounded-lg text-sm">Cancel</button>
              <button type="button" disabled={!selectedBookingSlot || bookingBusy} onClick={submitBooking}
                className="px-4 py-2 bg-blue-900 text-white rounded-lg text-sm font-semibold disabled:opacity-50">
                {bookingBusy ? 'Sending…' : 'Request appointment'}
              </button>
            </div>
        </dialog>
      )}

      {attachment && <div className="px-3 py-2 border-t text-xs text-slate-600 flex gap-2 items-center">
        <span className="truncate flex-1">Attached: {attachment.name} — shared with AI for this message only. Avoid sensitive information.</span>
        <button type="button" disabled={loading} onClick={() => setAttachment(null)} className="text-red-600">Remove</button>
      </div>}
      <form onSubmit={handleSend} className="compose flex gap-2">
        <input ref={uploadRef} type="file" accept=".pdf,.txt,.md" className="hidden" onChange={pickDocument}/>
        <button type="button" aria-label="Attach document" title="Attach PDF or text" disabled={loading || readingFile} onClick={() => uploadRef.current?.click()} className="border rounded-lg px-2 text-sm">{readingFile ? '…' : <Paperclip size={18}/>}</button>
        <button type="button" aria-label="Voice dictation" title="Uses your browser speech service; audio may be processed by its provider" disabled={loading} onClick={dictate} className="border rounded-lg px-2 text-sm">{listening ? <Square size={16}/> : <Mic size={18}/>}</button>
        <input
          type="text"
          ref={composer} aria-label="Message Bodhi" value={input}
          onChange={(event) => setInput(event.target.value)}
          disabled={loading || initializing}
          placeholder="Ask Bodhi anything…"
          className="flex-1 min-w-0 px-4 py-2.5 bg-slate-50 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-900/20 focus:border-blue-900 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={loading || initializing || readingFile || listening || !input.trim()}
          className="px-5 py-2.5 bg-blue-900 text-white rounded-xl hover:bg-blue-800 disabled:opacity-50 disabled:cursor-not-allowed font-medium text-sm flex items-center gap-2"
        >
          <span className="sr-only">Send</span>
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  );
}

