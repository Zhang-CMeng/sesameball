import { useEffect, useRef } from 'react';
import { useStore } from '../store/useStore';
import ReactMarkdown from 'react-markdown';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';

export default function ChatArea() {
  const { currentThreadId, messagesMap, generatingMap, toolStatusMap } = useStore();
  const messages = messagesMap[currentThreadId] || [];
  const isGenerating = generatingMap[currentThreadId] || false;
  const toolStatus = toolStatusMap[currentThreadId] || '';
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages, isGenerating, toolStatus]);

  return (
    <div className="flex-1 overflow-y-auto p-4 bg-gray-50">
      <div className="max-w-3xl mx-auto space-y-6 pb-20">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-20">
            <h2 className="text-2xl font-bold mb-2">我是 Sesameball</h2>
            <p>一个懂代码、能执行命令的生产级 AI 助手。</p>
          </div>
        )}
        
        {messages.map((msg, idx) => (
          <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] p-4 rounded-2xl ${msg.role === 'user' ? 'bg-blue-600 text-white rounded-br-none' : 'bg-white border text-gray-800 rounded-bl-none shadow-sm'}`}>
              {msg.role === 'user' ? (
                <div className="whitespace-pre-wrap">{msg.content}</div>
              ) : (
                <div className="prose prose-sm max-w-none">
                  <ReactMarkdown components={{
                    code({node, inline, className, children, ...props}: any) {
                      const match = /language-(\w+)/.exec(className || '')
                      return !inline && match ? (
                        <SyntaxHighlighter style={vscDarkPlus as any} language={match[1]} PreTag="div" {...props}>{String(children).replace(/\n$/, '')}</SyntaxHighlighter>
                      ) : <code className="bg-gray-100 px-1 py-0.5 rounded text-sm text-red-500" {...props}>{children}</code>
                    }
                  }}>{msg.content}</ReactMarkdown>
                </div>
              )}
            </div>
          </div>
        ))}

        {isGenerating && (
          <div className="flex justify-start">
             <div className="bg-white border p-4 rounded-2xl rounded-bl-none shadow-sm flex items-center gap-2 text-gray-500 text-sm">
               <span className="animate-pulse">⚙️ {toolStatus || '正在思考中...'}</span>
               <span className="w-2 h-4 bg-blue-500 animate-pulse inline-block"></span>
             </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>
    </div>
  );
}