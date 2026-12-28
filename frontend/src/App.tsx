import { useEffect, useRef } from 'react';
import Sidebar from './components/Sidebar';
import ChatArea from './components/ChatArea';
import ChatInput from './components/ChatInput';
import ApprovalModal from './components/ApprovalModal';
import { useStore } from './store/useStore';

const wsCache: Record<string, WebSocket> = {};

function App() {
  const { currentThreadId, setMessages, setInterrupt } = useStore();
  const activeWsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!currentThreadId) return;
    
    const existingMsgs = useStore.getState().messagesMap[currentThreadId];
    if (!existingMsgs) {
      fetch(`http://127.0.0.1:8888/api/sessions/${currentThreadId}/messages`)
        .then(res => res.json())
        .then(data => {
          const stateMsgs = useStore.getState().messagesMap[currentThreadId];
          if (!stateMsgs || stateMsgs.length === 0) setMessages(currentThreadId, data.messages || []);
        })
        .catch(console.error);
    }

    fetch(`http://127.0.0.1:8888/api/sessions/${currentThreadId}/status`)
      .then(res => res.json())
      .then(data => {
        if (data.has_interrupt) setInterrupt(data.data);
      })
      .catch(console.error);

  }, [currentThreadId]);

  useEffect(() => {
    if (!currentThreadId) return;

    if (!wsCache[currentThreadId]) {
      const ws = new WebSocket(`ws://127.0.0.1:8888/ws/chat/${currentThreadId}`);
      wsCache[currentThreadId] = ws;
      const threadId = currentThreadId;

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        const store = useStore.getState();

        if (data.type === 'token') store.appendToken(threadId, data.content);
        else if (data.type === 'status') store.setToolStatus(threadId, data.content);
        else if (data.type === 'interrupt') {
          if (store.currentThreadId === threadId) store.setInterrupt(data.data);
          store.setGenerating(threadId, false);
          store.setToolStatus(threadId, '');
        } else if (data.type === 'done') {
          store.setGenerating(threadId, false);
          store.setToolStatus(threadId, '');
        } else if (data.type === 'error') {
          store.addMessage(threadId, { role: 'agent', content: `**系统错误:** ${data.content}` });
          store.setGenerating(threadId, false);
          store.setToolStatus(threadId, '');
        }
      };

      ws.onclose = () => useStore.getState().setGenerating(threadId, false);
    }

    activeWsRef.current = wsCache[currentThreadId];
  }, [currentThreadId]);

  const handleSend = (text: string) => {
    const ws = activeWsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const threadId = currentThreadId;
    const store = useStore.getState();
    store.addMessage(threadId, { role: 'user', content: text });
    store.setGenerating(threadId, true);
    store.setToolStatus(threadId, '正在思考中...');
    
    // 发送时带上搜索开关
    ws.send(JSON.stringify({ 
      type: 'message', 
      content: text, 
      enable_search: store.enableSearch 
    }));
  };

  const handleResume = (decision: 'approve' | 'reject') => {
    const ws = activeWsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const threadId = currentThreadId;
    useStore.getState().setGenerating(threadId, true);
    ws.send(JSON.stringify({ type: 'resume', decision }));
    setInterrupt(null);
  };

  return (
    <div className="flex h-screen bg-gray-100 font-sans">
      <Sidebar />
      <div className="flex-1 flex flex-col relative h-full">
        <ChatArea />
        <ChatInput onSend={handleSend} />
      </div>
      <ApprovalModal onApprove={() => handleResume('approve')} onReject={() => handleResume('reject')} />
    </div>
  );
}
export default App;