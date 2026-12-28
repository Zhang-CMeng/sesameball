import { Send, Globe, GlobeLock } from 'lucide-react';
import { useState } from 'react';
import { useStore } from '../store/useStore';

export default function ChatInput({ onSend }: { onSend: (text: string) => void }) {
  const [text, setText] = useState('');
  const { currentThreadId, interrupt, generatingMap, enableSearch, setEnableSearch } = useStore();
  
  const isGenerating = generatingMap[currentThreadId] || false;
  const isDisabled = isGenerating || !!interrupt;

  const handleSend = () => {
    if (!text.trim() || isDisabled) return;
    onSend(text);
    setText('');
  };

  return (
    <div className="p-4 border-t bg-white absolute bottom-0 w-full">
      <div className="max-w-3xl mx-auto flex flex-col gap-2">
        
        {/* 搜索开关 */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setEnableSearch(!enableSearch)}
            disabled={isDisabled}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium transition-colors border ${
              enableSearch 
                ? 'bg-blue-50 text-blue-600 border-blue-200' 
                : 'bg-gray-100 text-gray-500 border-gray-200'
            }`}
          >
            {enableSearch ? <Globe size={14} /> : <GlobeLock size={14} />}
            {enableSearch ? '联网搜索已开启' : '仅本地知识'}
          </button>
        </div>

        {/* 输入框 */}
        <div className="relative flex items-center">
          <input
            type="text" 
            value={text} 
            onChange={(e) => setText(e.target.value)} 
            onKeyDown={(e) => e.key === 'Enter' && handleSend()}
            placeholder={interrupt ? "请先处理上方的高危审批..." : "给 Sesameball 发送消息..."}
            disabled={isDisabled}
            className="w-full py-3 pl-4 pr-12 bg-gray-50 border border-gray-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500 disabled:opacity-50"
          />
          <button 
            onClick={handleSend} 
            disabled={isDisabled || !text.trim()} 
            className="absolute right-2 p-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
          >
            <Send size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}