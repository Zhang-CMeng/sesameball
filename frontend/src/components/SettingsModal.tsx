import { useState, useEffect } from 'react';
import { X } from 'lucide-react';

export default function SettingsModal({ onClose }: { onClose: () => void }) {
  const [provider, setProvider] = useState('deepseek');
  const [model, setModel] = useState('deepseek-chat');
  const [apiKey, setApiKey] = useState('');
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    fetch('http://127.0.0.1:8888/api/config')
      .then(res => res.json())
      .then(data => {
        setProvider(data.provider || 'deepseek');
        setModel(data.model || 'deepseek-chat');
        setApiKey(data.api_key || '');
        setIsLoading(false);
      });
  }, []);

  const handleSave = async () => {
    await fetch('http://127.0.0.1:8888/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider, model, api_key: apiKey })
    });
    alert('配置已保存！新的设置将在下一次对话生效。');
    onClose();
  };

  if (isLoading) return null;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-xl w-[400px] overflow-hidden">
        <div className="flex justify-between items-center p-4 border-b">
          <h3 className="font-semibold text-lg">⚙️ 系统设置</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X size={20} /></button>
        </div>
        
        <div className="p-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">供应商 (Provider)</label>
            <select 
              value={provider} 
              onChange={(e) => setProvider(e.target.value)}
              className="w-full border border-gray-300 rounded-lg p-2 outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="deepseek">DeepSeek</option>
              {/* 以后可以在这里加 OpenAI, Qwen 等 */}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">模型 (Model)</label>
            <select 
              value={model} 
              onChange={(e) => setModel(e.target.value)}
              className="w-full border border-gray-300 rounded-lg p-2 outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="deepseek-chat">deepseek-chat (极速对话)</option>
              <option value="deepseek-reasoner">deepseek-reasoner (深度思考)</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">API Key</label>
            <input 
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="sk-..."
              className="w-full border border-gray-300 rounded-lg p-2 outline-none focus:ring-2 focus:ring-blue-500"
            />
            <p className="text-xs text-gray-500 mt-1">如果不修改，请保留原本包含 * 号的占位符</p>
          </div>
        </div>

        <div className="p-4 bg-gray-50 border-t flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 text-gray-600 hover:bg-gray-200 rounded-lg">取消</button>
          <button onClick={handleSave} className="px-4 py-2 bg-blue-600 text-white hover:bg-blue-700 rounded-lg">保存设置</button>
        </div>
      </div>
    </div>
  );
}