import React from 'react';
import { Maximize2, Snowflake, RotateCcw } from 'lucide-react';

interface GraphControlsProps {
  frozen: boolean;
  onFit: () => void;
  onFreeze: () => void;
  onReset: () => void;
}

export function GraphControls({ frozen, onFit, onFreeze, onReset }: GraphControlsProps) {
  return (
    <div className="flex gap-2">
      <button
        onClick={onFit}
        title="Ajustar vista"
        className="flex-1 flex items-center justify-center gap-1 py-1.5 text-xs border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
      >
        <Maximize2 className="w-3 h-3" /> Ajustar
      </button>
      <button
        onClick={onFreeze}
        title={frozen ? 'Descongelar' : 'Congelar'}
        className={`flex-1 flex items-center justify-center gap-1 py-1.5 text-xs border rounded-md transition-colors ${
          frozen ? 'bg-blue-100 border-blue-300 text-blue-700' : 'border-gray-300 hover:bg-gray-50'
        }`}
      >
        <Snowflake className="w-3 h-3" /> {frozen ? 'Descongelar' : 'Congelar'}
      </button>
      <button
        onClick={onReset}
        title="Reiniciar"
        className="flex-1 flex items-center justify-center gap-1 py-1.5 text-xs border border-gray-300 rounded-md hover:bg-gray-50 transition-colors"
      >
        <RotateCcw className="w-3 h-3" /> Reset
      </button>
    </div>
  );
}
