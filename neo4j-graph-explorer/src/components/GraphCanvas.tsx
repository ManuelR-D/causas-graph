import React from 'react';
import { Database } from 'lucide-react';
import { NodeDetailPanel } from './NodeDetailPanel';

interface GraphCanvasProps {
  containerRef: React.RefObject<HTMLDivElement | null>;
  hasRendered: boolean;
  loading: boolean;
  error: string | null;
  selectedNode: any;
  onCloseDetail: () => void;
}

export function GraphCanvas({ containerRef, hasRendered, loading, error, selectedNode, onCloseDetail }: GraphCanvasProps) {
  return (
    <div className="flex-1 relative bg-white overflow-hidden">
      <div
        id="neovis-container"
        ref={containerRef}
        className="absolute inset-0"
      />

      {!hasRendered && !loading && !error && (
        <div className="absolute inset-0 flex flex-col items-center justify-center text-gray-400 pointer-events-none bg-gray-50/80 backdrop-blur-sm z-20">
          <Database className="w-16 h-16 mb-4 opacity-20" />
          <p className="text-lg font-medium text-gray-600">Causa Sabag Montiel — Grafo de Conocimiento</p>
          <p className="text-sm mt-2 max-w-md text-center text-gray-500">
            Conectá a Neo4j y presioná "Dibujar grafo" para visualizar las entidades y relaciones del juicio oral.
          </p>
        </div>
      )}

      {selectedNode && (
        <NodeDetailPanel node={selectedNode} onClose={onCloseDetail} />
      )}
    </div>
  );
}
