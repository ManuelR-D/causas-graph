import React from 'react';
import { Database, Filter, Search, Play, Loader2 } from 'lucide-react';
import { ENTITY_TYPES, ENTITY_COLORS, RELATION_TYPES, PRESET_QUERIES } from '../constants';
import { GraphControls } from './GraphControls';

interface SidebarProps {
  // Connection
  url: string;
  user: string;
  password: string;
  onUrlChange: (v: string) => void;
  onUserChange: (v: string) => void;
  onPasswordChange: (v: string) => void;
  // Filters
  entityFilter: string;
  searchFilter: string;
  query: string;
  activeCypher: string;
  onEntityFilterChange: (v: string) => void;
  onSearchFilterChange: (v: string) => void;
  onQueryChange: (v: string) => void;
  onSelectPreset: (cypher: string) => void;
  // Actions
  loading: boolean;
  hasRendered: boolean;
  frozen: boolean;
  nodeCount: number;
  edgeCount: number;
  error: string | null;
  onRender: () => void;
  onFit: () => void;
  onFreeze: () => void;
  onReset: () => void;
}

export function Sidebar(props: SidebarProps) {
  const {
    url, user, password, onUrlChange, onUserChange, onPasswordChange,
    entityFilter, searchFilter, query, activeCypher,
    onEntityFilterChange, onSearchFilterChange, onQueryChange, onSelectPreset,
    loading, hasRendered, frozen, nodeCount, edgeCount, error,
    onRender, onFit, onFreeze, onReset,
  } = props;

  return (
    <div className="w-80 bg-white border-r border-gray-200 flex flex-col shadow-sm z-10 flex-shrink-0">
      {/* Header */}
      <div className="p-4 border-b border-gray-200 bg-gradient-to-r from-blue-50 to-indigo-50">
        <div className="flex items-center gap-2">
          <Database className="w-6 h-6 text-blue-600" />
          <h1 className="font-semibold text-lg text-gray-800">Causa Sabag Montiel</h1>
        </div>
        <p className="text-xs text-gray-500 mt-1">TOCF N°6 · Grafo de Conocimiento</p>
      </div>

      <div className="p-4 flex-1 overflow-y-auto space-y-4">
        {/* Connection */}
        <ConnectionSection
          url={url} user={user} password={password}
          onUrlChange={onUrlChange} onUserChange={onUserChange} onPasswordChange={onPasswordChange}
        />

        {/* Entity filter */}
        <div className="space-y-1.5">
          <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider flex items-center gap-1">
            <Filter className="w-3 h-3" /> Filtrar por tipo
          </label>
          <select
            value={entityFilter}
            onChange={(e) => onEntityFilterChange(e.target.value)}
            className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            <option value="">Todos</option>
            {ENTITY_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>

        {/* Search */}
        <div className="space-y-1.5">
          <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider flex items-center gap-1">
            <Search className="w-3 h-3" /> Buscar nodo
          </label>
          <input
            type="text"
            value={searchFilter}
            onChange={(e) => onSearchFilterChange(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && onRender()}
            placeholder="Ej: Sabag, Recoleta..."
            className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {/* Preset queries */}
        <div className="space-y-1.5">
          <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Consultas predefinidas</label>
          <div className="space-y-1 max-h-40 overflow-y-auto">
            {PRESET_QUERIES.map((pq, i) => (
              <button
                key={i}
                onClick={() => onSelectPreset(pq.cypher)}
                className={`w-full text-left px-2 py-1.5 rounded text-xs hover:bg-blue-50 transition-colors ${
                  query === pq.cypher && !entityFilter && !searchFilter ? 'bg-blue-100 text-blue-700 font-medium' : 'text-gray-600'
                }`}
              >
                {pq.label}
              </button>
            ))}
          </div>
        </div>

        {/* Cypher editor */}
        <div className="space-y-1.5">
          <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Query Cypher</label>
          <textarea
            value={activeCypher}
            onChange={(e) => onQueryChange(e.target.value)}
            rows={4}
            className="w-full px-3 py-2 border border-gray-300 rounded-md text-xs font-mono focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
          />
        </div>

        {/* Render button */}
        <button
          onClick={onRender}
          disabled={loading}
          className="w-full flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 text-white py-2.5 px-4 rounded-md font-medium transition-colors disabled:opacity-70 disabled:cursor-not-allowed shadow-sm"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
          {loading ? 'Cargando...' : 'Dibujar grafo'}
        </button>

        {/* Graph controls */}
        {hasRendered && (
          <GraphControls frozen={frozen} onFit={onFit} onFreeze={onFreeze} onReset={onReset} />
        )}

        {/* Error */}
        {error && <ErrorBanner message={error} />}

        {/* Legend */}
        <Legend entityFilter={entityFilter} onSelect={onEntityFilterChange} />

        {/* Relation legend */}
        <RelationLegend />
      </div>

      {/* Status bar */}
      {hasRendered && (
        <div className="p-3 border-t border-gray-200 text-xs text-gray-500 bg-gray-50">
          {nodeCount} nodos · {edgeCount} aristas{frozen && ' · ❄️ Congelado'}
        </div>
      )}
    </div>
  );
}

// ── Sub-components ──

function ConnectionSection({ url, user, password, onUrlChange, onUserChange, onPasswordChange }: {
  url: string; user: string; password: string;
  onUrlChange: (v: string) => void; onUserChange: (v: string) => void; onPasswordChange: (v: string) => void;
}) {
  return (
    <details className="group">
      <summary className="text-xs font-semibold text-gray-500 uppercase tracking-wider cursor-pointer select-none flex items-center gap-1">
        <Database className="w-3 h-3" /> Conexión Neo4j
      </summary>
      <div className="mt-2 space-y-2">
        <input
          type="text" value={url} onChange={(e) => onUrlChange(e.target.value)}
          placeholder="bolt://localhost:7687"
          className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <div className="flex gap-2">
          <input
            type="text" value={user} onChange={(e) => onUserChange(e.target.value)}
            placeholder="neo4j"
            className="flex-1 px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <input
            type="password" value={password} onChange={(e) => onPasswordChange(e.target.value)}
            placeholder="password"
            className="flex-1 px-3 py-1.5 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      </div>
    </details>
  );
}

function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="p-3 bg-red-50 border border-red-200 rounded-md flex items-start gap-2 text-red-700 text-sm">
      <svg className="w-4 h-4 mt-0.5 flex-shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="10" /><line x1="12" y1="8" x2="12" y2="12" /><line x1="12" y1="16" x2="12.01" y2="16" />
      </svg>
      <p className="break-words leading-relaxed">{message}</p>
    </div>
  );
}

function Legend({ entityFilter, onSelect }: { entityFilter: string; onSelect: (type: string) => void }) {
  return (
    <div className="space-y-1.5">
      <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Entidades</label>
      <div className="grid grid-cols-2 gap-1">
        {Object.entries(ENTITY_COLORS).map(([type, color]) => (
          <button
            key={type}
            onClick={() => onSelect(type)}
            className={`flex items-center gap-1.5 px-2 py-1 rounded text-xs hover:bg-gray-50 transition-colors ${
              entityFilter === type ? 'bg-gray-100 font-medium' : ''
            }`}
          >
            <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ backgroundColor: color }} />
            <span className="truncate">{type}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function RelationLegend() {
  return (
    <div className="space-y-1.5">
      <label className="text-xs font-semibold text-gray-500 uppercase tracking-wider">Relaciones</label>
      <div className="grid grid-cols-2 gap-1">
        {Object.entries(RELATION_TYPES).map(([type, color]) => (
          <div
            key={type}
            className="flex items-center gap-1.5 px-2 py-1 text-xs text-gray-600"
          >
            <span className="w-4 h-0.5 flex-shrink-0 rounded" style={{ backgroundColor: color }} />
            <span className="truncate">{type}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
