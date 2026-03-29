import React, { useState, useCallback } from 'react';
import { DEFAULT_CONNECTION, PRESET_QUERIES } from './constants';
import { useNeoVis } from './hooks/useNeoVis';
import { Sidebar } from './components/Sidebar';
import { GraphCanvas } from './components/GraphCanvas';

export default function App() {
  const [url, setUrl] = useState(DEFAULT_CONNECTION.url);
  const [user, setUser] = useState(DEFAULT_CONNECTION.user);
  const [password, setPassword] = useState(DEFAULT_CONNECTION.password);
  const [query, setQuery] = useState(PRESET_QUERIES[0].cypher);
  const [entityFilter, setEntityFilter] = useState('');
  const [searchFilter, setSearchFilter] = useState('');

  const {
    containerRef, error, loading, hasRendered, stats, frozen,
    selectedNode, setSelectedNode, renderGraph, fitView, toggleFreeze,
  } = useNeoVis();

  const buildCypher = useCallback((): string => {
    if (searchFilter) {
      const escaped = searchFilter.replace(/"/g, '\\"');
      return `MATCH (n)-[r]->(m) WHERE toLower(n.name) CONTAINS toLower("${escaped}") OR toLower(m.name) CONTAINS toLower("${escaped}") RETURN n, r, m LIMIT 200`;
    }
    if (entityFilter && !query.includes(`:${entityFilter}`)) {
      return `MATCH (n:\`${entityFilter}\`)-[r]->(m) RETURN n, r, m LIMIT 200`;
    }
    return query;
  }, [query, entityFilter, searchFilter]);

  const handleRender = useCallback(() => {
    renderGraph({ url, user, password }, buildCypher());
  }, [url, user, password, buildCypher, renderGraph]);

  const handleSelectPreset = useCallback((cypher: string) => {
    setQuery(cypher);
    setEntityFilter('');
    setSearchFilter('');
  }, []);

  const handleQueryChange = useCallback((value: string) => {
    setQuery(value);
    setEntityFilter('');
    setSearchFilter('');
  }, []);

  const handleReset = useCallback(() => {
    setEntityFilter('');
    setSearchFilter('');
    setQuery(PRESET_QUERIES[0].cypher);
  }, []);

  return (
    <div className="flex h-screen w-full bg-gray-50 text-gray-900 font-sans overflow-hidden">
      <Sidebar
        url={url} user={user} password={password}
        onUrlChange={setUrl} onUserChange={setUser} onPasswordChange={setPassword}
        entityFilter={entityFilter} searchFilter={searchFilter} query={query}
        activeCypher={buildCypher()}
        onEntityFilterChange={setEntityFilter} onSearchFilterChange={setSearchFilter}
        onQueryChange={handleQueryChange} onSelectPreset={handleSelectPreset}
        loading={loading} hasRendered={hasRendered} frozen={frozen}
        nodeCount={stats.nodeCount} edgeCount={stats.edgeCount}
        error={error}
        onRender={handleRender} onFit={fitView} onFreeze={toggleFreeze} onReset={handleReset}
      />
      <GraphCanvas
        containerRef={containerRef}
        hasRendered={hasRendered} loading={loading} error={error}
        selectedNode={selectedNode} onCloseDetail={() => setSelectedNode(null)}
      />
    </div>
  );
}
