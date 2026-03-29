import { ENTITY_COLORS } from '../constants';

/**
 * Resolve a node's color from Neo4j labels.
 *
 * LlamaIndex creates nodes with labels like ["__Node__", "__Entity__", "PERSONA"],
 * so the entity type is typically the 3rd label. We check all labels from every
 * available source.
 */
export function resolveNodeColor(neoNode: any, visNode?: any): string | null {
  // Collect all labels from every possible source
  const allLabels: string[] = [
    ...(visNode?.raw?.labels || []),
    ...(neoNode?.labels || []),
    ...(neoNode?.raw?.labels || []),
  ];

  // Also check the vis.js group
  if (visNode?.group) allLabels.push(visNode.group);
  if (neoNode?.group) allLabels.push(neoNode.group);

  for (const label of allLabels) {
    if (ENTITY_COLORS[label]) return ENTITY_COLORS[label];
  }

  return null;
}

export function darken(hex: string): string {
  const r = Math.max(0, parseInt(hex.slice(1, 3), 16) - 40);
  const g = Math.max(0, parseInt(hex.slice(3, 5), 16) - 40);
  const b = Math.max(0, parseInt(hex.slice(5, 7), 16) - 40);
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

export function lighten(hex: string): string {
  const r = Math.min(255, parseInt(hex.slice(1, 3), 16) + 40);
  const g = Math.min(255, parseInt(hex.slice(3, 5), 16) + 40);
  const b = Math.min(255, parseInt(hex.slice(5, 7), 16) + 40);
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

export function wrapLabel(text: string, maxLineLen = 20, maxLines = 3): string {
  if (!text) return '';
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let current = '';
  for (const word of words) {
    if (current && (current.length + word.length + 1) > maxLineLen) {
      lines.push(current);
      current = word;
      if (lines.length >= maxLines - 1) {
        current += '…';
        break;
      }
    } else {
      current = current ? `${current} ${word}` : word;
    }
  }
  if (current) lines.push(current);
  return lines.join('\n');
}
