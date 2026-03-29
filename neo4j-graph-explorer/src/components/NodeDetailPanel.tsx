import React from 'react';
import { isHiddenProp, filterDisplayLabels } from '../constants';

interface NodeDetailPanelProps {
  node: any;
  onClose: () => void;
}

export function NodeDetailPanel({ node, onClose }: NodeDetailPanelProps) {
  const props = node?.raw?.properties || {};
  const labels = filterDisplayLabels(node?.raw?.labels || []);
  const name = props.name || 'Nodo';

  const visibleProps = Object.entries(props).filter(([key]) => !isHiddenProp(key));

  return (
    <div className="absolute top-4 right-4 w-80 max-h-[60vh] overflow-y-auto bg-white border border-gray-200 rounded-lg shadow-lg z-30 p-4">
      <div className="flex items-start justify-between mb-3">
        <div className="flex-1 min-w-0 mr-2">
          <h3 className="font-semibold text-sm text-blue-700 break-words">
            {name}
          </h3>
          {labels.length > 0 && (
            <span className="inline-block mt-1 px-2 py-0.5 text-xs font-medium rounded-full bg-blue-50 text-blue-600 border border-blue-200">
              {labels.join(', ')}
            </span>
          )}
        </div>
        <button
          onClick={onClose}
          className="text-gray-400 hover:text-gray-700 text-lg leading-none flex-shrink-0"
        >
          ✕
        </button>
      </div>
      <table className="w-full text-xs">
        <tbody>
          {visibleProps.map(([key, val]) => (
            <tr key={key} className="border-b border-gray-100">
              <td className="py-1.5 pr-2 text-gray-400 whitespace-nowrap align-top font-mono">{key}</td>
              <td className="py-1.5 text-gray-700 break-words">{String(val)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
