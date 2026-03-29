import { useState, useRef, useCallback } from 'react';
import NeoVis from 'neovis.js';
import { ENTITY_COLORS, RELATION_TYPES, isHiddenProp } from '../constants';
import { resolveNodeColor, darken, lighten, wrapLabel } from '../utils/graph';

export interface GraphStats {
  nodeCount: number;
  edgeCount: number;
}

export interface ConnectionConfig {
  url: string;
  user: string;
  password: string;
}

export function useNeoVis() {
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [hasRendered, setHasRendered] = useState(false);
  const [stats, setStats] = useState<GraphStats>({ nodeCount: 0, edgeCount: 0 });
  const [frozen, setFrozen] = useState(false);
  const [selectedNode, setSelectedNode] = useState<any>(null);

  const containerRef = useRef<HTMLDivElement>(null);
  const vizRef = useRef<any>(null);
  const networkRef = useRef<any>(null);

  const buildLabelsConfig = useCallback(() => {
    const labels: any = {};
    Object.entries(ENTITY_COLORS).forEach(([type, color]) => {
      labels[type] = {
        label: 'name',
        value: 'pagerank',
        group: 'community',
        [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
          static: {
            color,
            shape: 'dot',
            font: { color: '#333', size: 10, strokeWidth: 2, strokeColor: '#fff' },
          },
          function: {
            title: (props: any) => {
              if (!props) return '';
              return Object.entries(props)
                .filter(([k]) => !isHiddenProp(k))
                .map(([k, v]) => `<b>${k}:</b> ${v}`)
                .join('<br/>');
            },
          },
        },
      };
    });
    // LlamaIndex uses __Node__ as the primary label, __Entity__ as secondary
    labels['__Node__'] = {
      label: 'name',
      [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
        static: {
          color: '#90a4ae',
          shape: 'dot',
          font: { color: '#333', size: 10, strokeWidth: 2, strokeColor: '#fff' },
        },
      },
    };
    labels['__Entity__'] = {
      label: 'name',
      [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
        static: {
          color: '#90a4ae',
          shape: 'dot',
          font: { color: '#333', size: 10, strokeWidth: 2, strokeColor: '#fff' },
        },
      },
    };
    labels['Chunk'] = {
      label: 'id',
      [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
        static: {
          color: '#546e7a',
          shape: 'diamond',
          font: { color: '#333', size: 8, strokeWidth: 2, strokeColor: '#fff' },
        },
      },
    };
    labels[NeoVis.NEOVIS_DEFAULT_CONFIG] = {
      label: 'name',
      [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
        static: {
          color: '#90a4ae',
          shape: 'dot',
          font: { color: '#333', size: 9, strokeWidth: 2, strokeColor: '#fff' },
        },
      },
    };
    return labels;
  }, []);

  const buildRelationshipsConfig = useCallback(() => {
    const rels: any = {};
    Object.entries(RELATION_TYPES).forEach(([type, color]) => {
      rels[type] = {
        [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
          static: {
            color: { color, highlight: '#1976d2', opacity: 0.8 },
            arrows: { to: { enabled: true, scaleFactor: 0.5 } },
            font: { color: '#555', size: 7, strokeWidth: 0, align: 'middle' },
          },
          function: {
            label: (edge: any) => edge.type || '',
          },
        },
      };
    });
    rels[NeoVis.NEOVIS_DEFAULT_CONFIG] = {
      [NeoVis.NEOVIS_ADVANCED_CONFIG]: {
        static: {
          color: { color: '#b0bec5', highlight: '#1976d2', opacity: 0.6 },
          arrows: { to: { enabled: true, scaleFactor: 0.5 } },
          font: { color: '#78909c', size: 7, strokeWidth: 0, align: 'middle' },
        },
        function: {
          label: (edge: any) => edge.type || '',
        },
      },
    };
    return rels;
  }, []);

  const postProcessNodes = useCallback((viz: any) => {
    // NeoVis v2 internal API
    const vizKeys = Object.keys(viz).filter(k => !k.startsWith('_events'));
    const net = viz.network || viz._network || viz._vis;
    const neovisNodes = viz.nodes || viz._nodes || {};

    networkRef.current = net;
    if (!net) return;

    try {
      const nodesDS = net.body.data.nodes;
      const edgesDS = net.body.data.edges;

      // Count connections per node
      const connCount: Record<string, number> = {};
      edgesDS.get().forEach((edge: any) => {
        connCount[edge.from] = (connCount[edge.from] || 0) + 1;
        connCount[edge.to] = (connCount[edge.to] || 0) + 1;
      });
      const maxConn = Math.max(1, ...Object.values(connCount));
      const updates: any[] = [];
      const allVisNodes = nodesDS.get();

      allVisNodes.forEach((visNode: any) => {
        const neoNode = neovisNodes[visNode.id];
        const color = resolveNodeColor(neoNode, visNode);
        const conns = connCount[visNode.id] || 1;
        const size = 8 + Math.round((conns / maxConn) * 32);

        // Must clear group — vis.js group styling overrides individual node colors
        const update: any = { id: visNode.id, size, group: undefined };

        if (visNode.label && visNode.label.length > 25) {
          update.label = wrapLabel(visNode.label);
        }

        const nodeColor = color || '#90a4ae';
        update.color = {
          background: nodeColor,
          border: darken(nodeColor),
          highlight: { background: lighten(nodeColor), border: nodeColor },
          hover: { background: lighten(nodeColor), border: nodeColor },
        };
        updates.push(update);
      });

      if (updates.length > 0) nodesDS.update(updates);
    } catch (e) {
      console.error('Could not apply entity colors/sizes', e);
    }

    setTimeout(() => {
      net.fit({ animation: { duration: 500, easingFunction: 'easeInOutQuad' } });
    }, 600);
  }, []);

  const renderGraph = useCallback((connection: ConnectionConfig, cypher: string) => {
    if (!containerRef.current) return;

    setLoading(true);
    setError(null);
    setSelectedNode(null);

    const config = {
      containerId: containerRef.current.id,
      neo4j: {
        serverUrl: connection.url,
        serverUser: connection.user,
        serverPassword: connection.password,
      },
      initialCypher: cypher,
      labels: buildLabelsConfig(),
      relationships: buildRelationshipsConfig(),
      visConfig: {
        nodes: { borderWidth: 1, borderWidthSelected: 3, scaling: { min: 10, max: 40 } },
        edges: { smooth: { type: 'continuous', roundness: 0.2 }, selectionWidth: 2 },
        physics: {
          enabled: true,
          solver: 'forceAtlas2Based',
          forceAtlas2Based: {
            gravitationalConstant: -50,
            centralGravity: 0.01,
            springLength: 100,
            springConstant: 0.08,
            damping: 0.4,
            avoidOverlap: 0.5,
          },
          stabilization: { iterations: 300, fit: true },
          maxVelocity: 30,
          minVelocity: 0.75,
        },
        interaction: {
          hover: true,
          tooltipDelay: 200,
          navigationButtons: false,
          keyboard: true,
          dragNodes: true,
          dragView: true,
          zoomView: true,
        },
      },
    };

    try {
      if (vizRef.current) {
        try { vizRef.current.clearNetwork(); } catch { /* ignore */ }
      }

      const viz = new NeoVis(config as any);
      vizRef.current = viz;

      // Register events BEFORE render — otherwise 'completed' may fire before handler is attached
      (viz as any).registerOnEvent('completed', () => {
        setLoading(false);
        setHasRendered(true);
        setFrozen(false);

        const nc = Object.keys((viz as any)._nodes || {}).length;
        const ec = Object.keys((viz as any)._edges || {}).length;
        setStats({ nodeCount: nc, edgeCount: ec });

        postProcessNodes(viz);
      });

      (viz as any).registerOnEvent('error', (e: any) => {
        setError(e?.error?.message || e?.message || 'Error de conexión. Verificá credenciales y query.');
        setLoading(false);
      });

      (viz as any).registerOnEvent('clickNode', (e: any) => {
        if (e.node) setSelectedNode(e.node);
      });

      viz.render();

      // Double-click to expand: fetch all relationships for the clicked node
      // Must attach after render() so the vis.js network exists
      const attachDoubleClick = () => {
        const net = (viz as any).network || (viz as any)._network;
        if (!net) {
          setTimeout(attachDoubleClick, 200);
          return;
        }
        net.on('doubleClick', (params: any) => {
          if (!params.nodes || params.nodes.length === 0) return;
          const nodeId = params.nodes[0];

          const neovisNodes = (viz as any).nodes || (viz as any)._nodes || {};
          const neoNode = neovisNodes[nodeId];
          const neo4jId = neoNode?.id ?? nodeId;

          const expandCypher = `MATCH (n)-[r]-(m) WHERE id(n) = ${neo4jId} RETURN n, r, m`;
          try {
            (viz as any).updateWithCypher(expandCypher);
          } catch (err) {
            console.warn('Could not expand node', err);
          }
        });
      };
      attachDoubleClick();
    } catch (err: any) {
      setError(err.message || 'Error al inicializar el grafo.');
      setLoading(false);
    }
  }, [buildLabelsConfig, buildRelationshipsConfig, postProcessNodes]);

  const fitView = useCallback(() => {
    networkRef.current?.fit({ animation: { duration: 500, easingFunction: 'easeInOutQuad' } });
  }, []);

  const toggleFreeze = useCallback(() => {
    if (!networkRef.current) return;
    const next = !frozen;
    networkRef.current.setOptions({ physics: { enabled: !next } });
    setFrozen(next);
  }, [frozen]);

  return {
    containerRef,
    error,
    loading,
    hasRendered,
    stats,
    frozen,
    selectedNode,
    setSelectedNode,
    renderGraph,
    fitView,
    toggleFreeze,
  };
}
