export const ENTITY_TYPES = [
  'PERSONA', 'ORGANIZACION', 'LUGAR', 'EVENTO', 'EVIDENCIA',
  'TESTIMONIO', 'CARGO', 'DELITO', 'AUDIENCIA', 'COMUNICACION', 'ALIAS',
] as const;

export type EntityType = (typeof ENTITY_TYPES)[number];

export const ENTITY_COLORS: Record<string, string> = {
  PERSONA:      '#e57373',
  ORGANIZACION: '#64b5f6',
  LUGAR:        '#81c784',
  EVENTO:       '#ffb74d',
  EVIDENCIA:    '#ba68c8',
  TESTIMONIO:   '#4dd0e1',
  CARGO:        '#a1887f',
  DELITO:       '#ff8a65',
  AUDIENCIA:    '#aed581',
  COMUNICACION: '#f06292',
  ALIAS:        '#fff176',
};

export const RELATION_TYPES: Record<string, string> = {
  DECLARO_EN:       '#90a4ae',
  ACUSADO_DE:       '#ef5350',
  PARTICIPO_EN:     '#ab47bc',
  PERTENECE_A:      '#42a5f5',
  UBICADO_EN:       '#66bb6a',
  OCURRIO_EN:       '#ffa726',
  TIENE_CARGO:      '#8d6e63',
  PRESENTO:         '#7e57c2',
  COMUNICO_CON:     '#ec407a',
  IDENTIFICADO_CON: '#26c6da',
  DEFIENDE_A:       '#5c6bc0',
  INCAUTO:          '#d4e157',
  VINCULADO_A:      '#78909c',
  CONTRADICE_A:     '#f44336',
  CORROBORA_A:      '#4caf50',
  CONOCIDO_COMO:    '#ffca28',
};

export interface PresetQuery {
  label: string;
  cypher: string;
}

export const PRESET_QUERIES: PresetQuery[] = [
  { label: 'Todo el grafo (limitado)', cypher: 'MATCH (n:__Entity__)-[r]->(m:__Entity__) RETURN n, r, m LIMIT 300' },
  { label: 'Personas y sus relaciones', cypher: 'MATCH (p:PERSONA)-[r]->(m) RETURN p, r, m LIMIT 200' },
  { label: 'Red de comunicaciones', cypher: 'MATCH (p1:PERSONA)-[r:COMUNICO_CON]->(p2:PERSONA) RETURN p1, r, p2 LIMIT 200' },
  { label: 'Acusados y delitos', cypher: 'MATCH (p:PERSONA)-[r:ACUSADO_DE]->(d:DELITO) RETURN p, r, d' },
  { label: 'Evidencia vinculada', cypher: 'MATCH (e:EVIDENCIA)-[r]-(n) RETURN e, r, n LIMIT 200' },
  { label: 'Audiencias y testimonios', cypher: 'MATCH (a:AUDIENCIA)-[r]-(n) RETURN a, r, n LIMIT 200' },
  { label: 'Organizaciones', cypher: 'MATCH (o:ORGANIZACION)-[r]-(n) RETURN o, r, n LIMIT 200' },
  { label: 'Lugares mencionados', cypher: 'MATCH (l:LUGAR)-[r]-(n) RETURN l, r, n LIMIT 200' },
  { label: '🔴 Contradicciones', cypher: 'MATCH (a)-[r:CONTRADICE_A]->(b) RETURN a, r, b LIMIT 200' },
  { label: '🟢 Corroboraciones', cypher: 'MATCH (a)-[r:CORROBORA_A]->(b) RETURN a, r, b LIMIT 200' },
  { label: '🔴🟢 Contradicciones + Corroboraciones', cypher: 'MATCH (a)-[r:CONTRADICE_A|CORROBORA_A]->(b) RETURN a, r, b LIMIT 300' },
  { label: 'Contradicciones con justificación', cypher: 'MATCH (a)-[r:CONTRADICE_A|CORROBORA_A]->(b) WHERE r.justificacion IS NOT NULL RETURN a, r, b LIMIT 200' },
  { label: 'Nodos más conectados', cypher: 'MATCH (n)-[r]->(m) WITH n, count(r) AS rels ORDER BY rels DESC LIMIT 20 MATCH (n)-[r2]->(m2) RETURN n, r2, m2' },
];

export const DEFAULT_CONNECTION = {
  url: 'bolt://localhost:7687',
  user: 'neo4j',
  password: '',
};

const HIDDEN_PROPS = new Set([
  'embedding', 'embeddings', 'vector', 'vectors',
  'triplet_source_id', 'creation_date', 'last_modified_date',
  '_node_type', '_node_content', 'ref_doc_id', 'doc_id', 'document_id',
]);

export function isHiddenProp(key: string): boolean {
  if (HIDDEN_PROPS.has(key)) return true;
  const lower = key.toLowerCase();
  return lower.includes('embedding') || lower.includes('vector');
}

/** Labels to hide from the detail panel display */
const INTERNAL_LABELS = new Set(['__Node__', '__Entity__', 'Chunk']);

export function filterDisplayLabels(labels: string[]): string[] {
  return labels.filter(l => !INTERNAL_LABELS.has(l));
}
