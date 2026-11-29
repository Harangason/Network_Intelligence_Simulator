"""Read graph context from canonical relations and the current derived generation."""
from collections import deque

from backend.nis.knowledge.stores import GraphStore
from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable


class PostgresGraphStore(GraphStore):
    def __init__(self, vectors):
        self.vectors = vectors

    @staticmethod
    def _node(record):
        meta = record['metadata']
        return {'id': str(meta['object_id']), 'type': meta['object_type'],
                'properties': {**meta, 'text': record['text']}}

    def _nodes(self, ids):
        with self.vectors._connection() as connection:
            rows = connection.execute(
                "SELECT text,metadata FROM engineering_knowledge_vectors WHERE project_id=%s "
                "AND space=%s AND metadata->>'object_id'=ANY(%s)",
                (self.vectors.project_id, self.vectors.space, list(ids))).fetchall()
            return [self._node(row) for row in rows]

    def get_neighbors(self, node_id, *, direction='both', edge_types=None):
        if direction not in {'both', 'in', 'out'}:
            raise ValueError('Invalid graph direction.')
        with self.vectors._connection() as connection:
            rows = connection.execute(
                "SELECT id,source_id,target_id,relation_type,attributes,source,provenance,review_state,approval_state "
                "FROM engineering_relations WHERE project_id=%s AND (source_id=%s OR target_id=%s) "
                "AND review_state<>'rejected' AND approval_state<>'rejected' ORDER BY id",
                (self.vectors.project_id, node_id, node_id)).fetchall()
        edges = [row for row in rows
                 if (direction != 'in' or str(row['target_id']) == node_id)
                 and (direction != 'out' or str(row['source_id']) == node_id)
                 and (not edge_types or row['relation_type'] in edge_types)]
        nodes = {node['id']: node for node in self._nodes(
            [str(row['target_id']) if str(row['source_id']) == node_id else str(row['source_id']) for row in edges])}
        result = []
        for row in edges:
            other = str(row['target_id']) if str(row['source_id']) == node_id else str(row['source_id'])
            if other in nodes:
                result.append({'node': nodes[other], 'edge': {
                    'id': str(row['id']), 'source_id': str(row['source_id']),
                    'target_id': str(row['target_id']), 'type': row['relation_type'],
                    'properties': {**(row.get('attributes') or {}), 'source': row['source'],
                                   'provenance': row.get('provenance') or {},
                                   'review_state': row['review_state'], 'approval_state': row['approval_state']}}})
        return result

    def traverse(self, start_id, *, max_depth=2, edge_types=None):
        visited, queue, result = {start_id}, deque([(start_id, [start_id], [])]), []
        while queue:
            current, path, edges = queue.popleft()
            if len(path)-1 >= max_depth:
                continue
            for item in self.get_neighbors(current, edge_types=edge_types):
                other = item['node']['id']
                if other in visited:
                    continue
                visited.add(other)
                if len(visited) > 10000:
                    raise KnowledgeIndexUnavailable('Graph context exceeds its explicit 10000-node budget.')
                next_path, next_edges = [*path, other], [*edges, item['edge']['id']]
                result.append({**item, 'distance': len(next_edges), 'path': next_path, 'edge_path': next_edges})
                queue.append((other, next_path, next_edges))
        return result

    def find_path(self, source_id, target_id, *, max_depth=8):
        if source_id == target_id and self._nodes([source_id]):
            return {'nodes': [source_id], 'edges': [], 'hop_count': 0}
        for item in self.traverse(source_id, max_depth=max_depth):
            if item['node']['id'] == target_id:
                return {'nodes': item['path'], 'edges': item['edge_path'], 'hop_count': item['distance']}
        return None

    def search_entities(self, query, *, limit=20):
        return [self._node(row) for row in self.vectors.search_keywords(query, limit=limit)]

    def get_subgraph(self, node_ids, *, depth=1):
        nodes = {node['id']: node for node in self._nodes(node_ids)}
        for root in list(nodes):
            for item in self.traverse(root, max_depth=depth):
                nodes[item['node']['id']] = item['node']
        with self.vectors._connection() as connection:
            rows = connection.execute(
                "SELECT id,source_id,target_id,relation_type,attributes FROM engineering_relations "
                "WHERE project_id=%s AND source_id=ANY(%s::uuid[]) AND target_id=ANY(%s::uuid[]) "
                "AND review_state<>'rejected' AND approval_state<>'rejected' ORDER BY id",
                (self.vectors.project_id, list(nodes), list(nodes))).fetchall()
        edges = [{'id':str(row['id']), 'source_id':str(row['source_id']), 'target_id':str(row['target_id']),
                  'type':row['relation_type'], 'properties':row.get('attributes') or {}} for row in rows]
        return {'nodes': [nodes[key] for key in sorted(nodes)], 'edges': edges}

    def add_node(self, *args, **kwargs):
        raise RuntimeError('Use canonical engineering commands to change graph sources.')

    update_node = delete_node = add_edge = remove_edge = add_node
