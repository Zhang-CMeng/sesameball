import { useEffect, useState } from 'react';
import { Plus, MessageSquare, Settings, Edit2, Trash2 } from 'lucide-react';
import { useStore } from '../store/useStore';
import SettingsModal from './SettingsModal';

export default function Sidebar() {
  const { sessions, setSessions, currentThreadId, setThreadId } = useStore();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [showSettings, setShowSettings] = useState(false);

  const fetchSessions = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8888/api/sessions');
      const data = await res.json();
      setSessions(data.sessions || []);
      if (data.sessions && data.sessions.length > 0 && !currentThreadId) setThreadId(data.sessions[0].id);
    } catch (e) { console.error(e); }
  };

  useEffect(() => { fetchSessions(); }, []);

  const createSession = async () => {
    try {
      const res = await fetch('http://127.0.0.1:8888/api/sessions', { method: 'POST' });
      const data = await res.json();
      setSessions([{ id: data.id, title: "新会话" }, ...sessions]);
      setThreadId(data.id);
    } catch (e) { console.error(e); }
  };

  const deleteSession = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    if (!confirm('确定要彻底删除该会话及其所有记忆吗？')) return;
    await fetch(`http://127.0.0.1:8888/api/sessions/${id}`, { method: 'DELETE' });
    if (currentThreadId === id) setThreadId('');
    fetchSessions();
  };

  const saveRename = async (id: string) => {
    if (!editTitle.trim()) return;
    await fetch(`http://127.0.0.1:8888/api/sessions/${id}`, { 
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: editTitle })
    });
    setEditingId(null);
    fetchSessions();
  };

  return (
    <>
      <div className="w-64 bg-gray-900 text-gray-300 flex flex-col h-full flex-shrink-0">
        <div className="p-4">
          <button onClick={createSession} className="w-full flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg transition-colors">
            <Plus size={18} /> 新建对话
          </button>
        </div>
        
        <div className="flex-1 overflow-y-auto px-2 space-y-1">
          {sessions.map((s) => (
            <div 
              key={s.id}
              onClick={() => setThreadId(s.id)}
              className={`group flex items-center justify-between p-3 rounded-lg cursor-pointer transition-colors ${currentThreadId === s.id ? 'bg-gray-800 text-white' : 'hover:bg-gray-800'}`}
            >
              <div className="flex items-center gap-2 overflow-hidden flex-1">
                <MessageSquare size={16} className="flex-shrink-0" />
                {editingId === s.id ? (
                  <input autoFocus value={editTitle} onChange={(e) => setEditTitle(e.target.value)} onBlur={() => saveRename(s.id)} onKeyDown={(e) => e.key === 'Enter' && saveRename(s.id)} className="bg-gray-700 text-white text-sm px-1 rounded w-full outline-none" />
                ) : <span className="text-sm truncate">{s.title}</span>}
              </div>
              <div className="hidden group-hover:flex items-center gap-1">
                <button onClick={(e) => { e.stopPropagation(); setEditingId(s.id); setEditTitle(s.title); }} className="p-1 hover:text-blue-400"><Edit2 size={14} /></button>
                <button onClick={(e) => deleteSession(e, s.id)} className="p-1 hover:text-red-400"><Trash2 size={14} /></button>
              </div>
            </div>
          ))}
        </div>
        <div className="p-4 border-t border-gray-800">
          <button onClick={() => setShowSettings(true)} className="flex items-center gap-2 text-sm hover:text-white">
            <Settings size={16} /> 设置
          </button>
        </div>
      </div>

      {showSettings && <SettingsModal onClose={() => setShowSettings(false)} />}
    </>
  );
}