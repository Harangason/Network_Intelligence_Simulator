import { compileBooleanSearch } from '../../../shared/lib/boolean-search.ts';
import type { Catalog, Technology } from '../../../shared/api/types';

const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};

export function registeredTechnologies(catalog: Pick<Catalog, 'domains'>): Technology[] {
  const unique = new Map<string, Technology>();
  for (const domain of catalog.domains) {
    for (const technology of domain.technologies) {
      if (!unique.has(technology.id)) unique.set(technology.id, technology);
    }
  }
  return [...unique.values()];
}

export const compact = (value: string): string => value.normalize('NFKD')
  .replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');

function editDistance(left: string, right: string): number {
  let previous = Array.from({ length: right.length + 1 }, (_, index) => index);
  for (let row = 1; row <= left.length; row += 1) {
    const current = [row];
    for (let column = 1; column <= right.length; column += 1) {
      current[column] = Math.min(
        previous[column] + 1,
        current[column - 1] + 1,
        previous[column - 1] + (left[row - 1] === right[column - 1] ? 0 : 1),
      );
    }
    previous = current;
  }
  return previous[right.length];
}

function searchScore(technology: Technology, query: string): number {
  // Metadata is an exact token: LIN must not match every DATA_LINK profile.
  const metadata = [technology.family, technology.layer, technology.medium, technology.implementation_status]
    .filter((value): value is string => typeof value === 'string').map(compact);
  if (metadata.includes(query)) return 5;
  const terms = [technology.id, technology.label, ...(technology.aliases ?? [])]
    .filter((value): value is string => typeof value === 'string')
    .map(compact);
  let best = Number.POSITIVE_INFINITY;
  for (const term of terms) {
    if (term === query) return 0;
    if (term.startsWith(query)) best = Math.min(best, 10 + term.length - query.length);
    else if (term.includes(query)) best = Math.min(best, 20 + term.length - query.length);
    else if (query.length >= 4 && Math.abs(term.length - query.length) <= 2) {
      const distance = editDistance(query, term);
      if (distance <= (query.length >= 7 ? 2 : 1)) best = Math.min(best, 30 + distance);
    }
    if (query.length >= 3) {
      let position = 0;
      for (const letter of term) if (letter === query[position]) position += 1;
      if (position === query.length) best = Math.min(best, 50 + term.length - query.length);
    }
  }
  return best;
}

export function fuzzyTechnologySearch(technologies: Technology[], input: string): Technology[] {
  return searchTechnologies(technologies, input).technologies;
}

export function searchTechnologies(technologies: Technology[], input: string): { technologies: Technology[]; error: string | null } {
  const expression = compileBooleanSearch<Technology>(input, value => technology => {
    const query = compact(value);
    return !!query && Number.isFinite(searchScore(technology, query));
  });
  if (expression.error) return { technologies: [], error: expression.error };
  if (!input.trim()) return { technologies, error: null };
  const matches = technologies.filter(expression.matches);
  // Preserve relevance ranking for a single ordinary fuzzy term. Expressions
  // retain catalog order: excluding a term must never increase its relevance.
  if (/[()"]|(?:^|\s)(?:UND|AND|ODER|OR|NICHT|NOT)(?=\s|$)/i.test(input)) {
    return { technologies: matches, error: null };
  }
  const query = compact(input);
  return { error: null, technologies: rankTechnologies(matches, query) };
}

function rankTechnologies(technologies: Technology[], query: string): Technology[] {
  return technologies.map((technology, index) => ({ technology, index, score: searchScore(technology, query) }))
    .filter(item => Number.isFinite(item.score))
    .sort((left, right) => left.score - right.score || left.index - right.index)
    .map(item => item.technology);
}

export function parameterTechnologySelection(
  parameters: Record<string, unknown>,
  context: Record<string, unknown>,
): { domainId: string; technologyId: string } {
  const wizard = record(context.agent_wizard_status);
  const confirmed = Boolean(wizard.confirmed_at);
  const domainId = typeof parameters.industry === 'string' && parameters.industry.trim()
    ? parameters.industry
    : confirmed && typeof wizard.model_type === 'string' ? wizard.model_type : '';
  if (typeof parameters.technology === 'string' && parameters.technology.trim()) {
    return { domainId, technologyId: parameters.technology };
  }
  const counts = confirmed && Array.isArray(wizard.communication_system_counts)
    ? wizard.communication_system_counts : [];
  const ids = [...new Set(counts
    .map(item => record(item))
    .filter(item => typeof item.id === 'string' && Number(item.count) > 0)
    .map(item => String(item.id)))];
  return { domainId, technologyId: ids.length === 1 ? ids[0] : '' };
}
