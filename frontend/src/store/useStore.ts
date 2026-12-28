import { create } from 'zustand';

export type Message = { role: 'user' | 'agent'; content: string };
export type InterruptData = { action: string; content?: string; command?: string } | null;
export type Session = { id: string; title: string };

interface AppState {
  sessions: Session[];
  currentThreadId: string;
  messagesMap: Record<string, Message[]>;
  generatingMap: Record<string, boolean>;
  toolStatusMap: Record<string, string>;
  interrupt: InterruptData;
  enableSearch: boolean; // 【新增】

  setSessions: (sessions: Session[]) => void;
  setThreadId: (id: string) => void;
  setMessages: (id: string, messages: Message[]) => void;
  addMessage: (id: string, msg: Message) => void;
  appendToken: (id: string, token: string) => void;
  setGenerating: (id: string, status: boolean) => void;
  setToolStatus: (id: string, status: string) => void;
  setInterrupt: (data: InterruptData) => void;
  setEnableSearch: (enabled: boolean) => void; // 【新增】
}

export const useStore = create<AppState>((set) => ({
  sessions: [],
  currentThreadId: '',
  messagesMap: {},
  generatingMap: {},
  toolStatusMap: {},
  interrupt: null,
  enableSearch: true, // 默认开启

  setSessions: (sessions) => set({ sessions }),
  setThreadId: (id) => set({ currentThreadId: id, interrupt: null }),
  setMessages: (id, messages) => set((state) => ({ messagesMap: { ...state.messagesMap, [id]: messages } })),
  addMessage: (id, msg) => set((state) => ({ messagesMap: { ...state.messagesMap, [id]: [...(state.messagesMap[id] || []), msg] } })),
  
  appendToken: (id, token) => set((state) => {
    const currentMsgs = [...(state.messagesMap[id] || [])];
    const lastMsg = currentMsgs[currentMsgs.length - 1];
    if (lastMsg && lastMsg.role === 'agent') {
      currentMsgs[currentMsgs.length - 1] = { ...lastMsg, content: lastMsg.content + token };
    } else {
      currentMsgs.push({ role: 'agent', content: token });
    }
    return { messagesMap: { ...state.messagesMap, [id]: currentMsgs } };
  }),

  setGenerating: (id, status) => set((state) => ({ generatingMap: { ...state.generatingMap, [id]: status } })),
  setToolStatus: (id, status) => set((state) => ({ toolStatusMap: { ...state.toolStatusMap, [id]: status } })),
  setInterrupt: (data) => set({ interrupt: data }),
  setEnableSearch: (enabled) => set({ enableSearch: enabled }), // 【新增】
}));