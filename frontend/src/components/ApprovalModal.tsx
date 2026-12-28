import { useStore } from '../store/useStore';
import { AlertTriangle } from 'lucide-react';

export default function ApprovalModal({ onApprove, onReject }: { onApprove: () => void, onReject: () => void }) {
  const interrupt = useStore((state) => state.interrupt);
  
  if (!interrupt) return null;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-xl w-[500px] overflow-hidden">
        <div className="bg-red-50 p-4 border-b border-red-100 flex items-center gap-2 text-red-600">
          <AlertTriangle size={20} />
          <h3 className="font-semibold">⚠️ 拦截到高危操作</h3>
        </div>
        <div className="p-6">
          <p className="text-sm text-gray-500 mb-2">Agent 请求执行：<span className="font-bold text-gray-800">{interrupt.action}</span></p>
          <pre className="bg-gray-900 text-green-400 p-4 rounded-lg text-sm overflow-x-auto max-h-60">
            {interrupt.content || interrupt.command || '无内容'}
          </pre>
        </div>
        <div className="p-4 bg-gray-50 flex justify-end gap-3">
          <button onClick={onReject} className="px-4 py-2 text-gray-600 hover:bg-gray-200 rounded-lg">拒绝</button>
          <button onClick={onApprove} className="px-4 py-2 bg-blue-600 text-white hover:bg-blue-700 rounded-lg">同意并执行</button>
        </div>
      </div>
    </div>
  );
}