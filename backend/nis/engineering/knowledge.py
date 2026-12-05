"""Regenerable PostgreSQL knowledge index over the canonical engineering model."""
from __future__ import annotations

import json
from pathlib import Path
from hashlib import sha256
from typing import Any
from contextlib import nullcontext
from uuid import NAMESPACE_URL, uuid5

from backend.nis.knowledge import EngineeringContextBuilder, HybridRetrievalService, KnowledgeDocument
from backend.nis.knowledge.postgres import PostgresVectorStore, fingerprint
from backend.nis.knowledge.postgres_graph import PostgresGraphStore
from backend.nis.knowledge.embedding_roles import configured_embedding_role
from backend.nis.knowledge.postgres import KnowledgeIndexUnavailable
from backend.nis.knowledge.ingestion import EngineeringChunker
from backend.nis.intelligence.engineering.semantic_intelligence.ontology import ConceptOntology
from backend.nis.infrastructure.persistence.db import get_connection
from backend.nis.engineering.projects.project_context import current_project_id
from backend.nis.domain.vocabulary import EngineeringValidationError
from backend.nis.intelligence.engineering.semantic_intelligence.models import SemanticConcept


class CanonicalKnowledgeService:
    ENTITY_TABLES = (
        ("HardwareNode", "engineering_hardware_nodes", ""),
        ("Function", "engineering_functions", ""),
        ("Interface", "engineering_interfaces", ", interface_type"),
        ("Message", "engineering_messages", ""),
        ("Signal", "engineering_signals", ""),
    )

    def __init__(self, *, transformer=None, ontology=None):
        self.transformer = transformer or configured_embedding_role()
        self.ontology = ontology if ontology is not None else ConceptOntology()

    def _source_rows(self, connection, project):
        if current_project_id()!=project or connection.execute(
                'SELECT 1 FROM engineering_deleted_projects WHERE project_id=%s',(project,)).fetchone():
            raise KnowledgeIndexUnavailable('Knowledge source project is unavailable.')
        # Sources use the existing governed proposal/review authority. Private
        # document text is never loaded from another project or auto-published.
        rows = connection.execute(
            "SELECT proposal_id,provenance,reviewed_by,review_reason,updated_at "
            "FROM engineering_optimization_proposals WHERE project_id=%s "
            "AND category='ENGINEERING_KNOWLEDGE' AND status='ACCEPTED' ORDER BY proposal_id", (project,)).fetchall()
        from backend.nis.engineering.experience_binding import valid_experience_binding
        filtered = []
        for row in rows:
            provenance = row.get('provenance') or {}
            source = provenance.get('knowledge_source') or {}
            binding = provenance.get('phase2_experience')
            if str(source.get('source_uri') or '').startswith('urn:nis:experience:'):
                if not valid_experience_binding(connection, project, binding, source):
                    continue
            elif binding is not None:
                continue
            filtered.append(row)
        return filtered

    def _project_ontology(self, source_rows, project):
        concepts=self.ontology.concepts()
        for row in source_rows:
            if not row['reviewed_by'] or not row['review_reason']:
                raise KnowledgeIndexUnavailable('Knowledge source lacks an explicit recorded review.')
            source=validate_knowledge_source((row['provenance'] or {}).get('knowledge_source') or {})
            identities={entry['key']:'PROJECT_CONCEPT_'+fingerprint([project,source['source_uri'],entry['key']])
                        for entry in source['concepts']}
            parents={entry['key']:entry['parent'] for entry in source['concepts']}
            for entry in source['concepts']:
                parent=identities.get(entry['parent'],entry['parent'])
                family=entry['parent']
                while family in parents:family=parents[family]
                base=self.ontology.get(family)
                provenance={'scope':'project_private','project_id':project,'proposal_id':str(row['proposal_id']),
                    'source_uri':source['source_uri'],'source_revision':source['revision'],
                    'source_sha256':source['source_sha256'],'source_quote':entry['quote'],
                    'source_start':entry['start'],'source_end':entry['end'],
                    'reviewed_by':row['reviewed_by'],'authority':'advisory_only',
                    'evidence_kind':'human_reviewed_concept_interpretation'}
                concepts.append(SemanticConcept(identities[entry['key']],entry['key'],entry['name'],entry['definition'],
                    aliases=tuple(entry['aliases']),parent_concept_id=parent,
                    semantic_type=base.semantic_type if base else 'ENGINEERING_TOPIC',
                    relations=tuple({'type':r['type'],'target':identities.get(r['target'],r['target']),
                        'evidence':{**provenance,'source_quote':r['quote'],'source_start':r['start'],'source_end':r['end']}}
                        for r in entry['relations']),status='REVIEWED_PROJECT_CONCEPT',provenance=provenance))
        return ConceptOntology(concepts)

    def concept_catalog(self):
        project=current_project_id()
        with get_connection() as connection:
            ontology=self._project_ontology(self._source_rows(connection,project),project)
            return {'items':[c.to_dict() for c in ontology.concepts()], 'count':len(ontology.concepts()),
                    'scope':'current_project_and_public_references','manifest':ontology.manifest()}

    def _documents(self, connection, project, *, ontology=None, source_rows=None):
        if source_rows is None:source_rows=self._source_rows(connection,project)
        if ontology is None:ontology=self._project_ontology(source_rows,project)
        yield from ontology.documents()
        for row in source_rows:
            if not row['reviewed_by'] or not row['review_reason']:
                raise KnowledgeIndexUnavailable('Knowledge source lacks an explicit recorded review.')
            source = validate_knowledge_source((row['provenance'] or {}).get('knowledge_source') or {})
            proposal_id = str(row['proposal_id'])
            for chunk in EngineeringChunker().document_chunks(source_id=proposal_id, text=source['text']):
                locator = {key:chunk.metadata[key] for key in ('source_start','source_end','source_sha256','chunking_version')}
                yield KnowledgeDocument(
                    object_id=str(uuid5(NAMESPACE_URL, f'urn:nis:knowledge-source:{proposal_id}:{chunk.chunk_id}')),
                    object_type='Document', text=chunk.text, source_id=source['source_uri'],
                    version=source['source_sha256'], created_at='', approval_state='reviewed',
                    knowledge_level='L3_VALIDATED', evidence=({'proposal_id':proposal_id,
                        'source_name':source['name'],'source_revision':source['revision'], **locator},),
                    extra_metadata={'project_id':project,'scope':'project_private','proposal_id':proposal_id,
                        'source_name':source['name'],'advisory_only':True,'requires_current_validation':True})
        for object_type, table, extra_columns in self.ENTITY_TABLES:
            cursor = connection.execute(
                f"SELECT id,name,description,domain,source,review_state,approval_state,version,created_at"
                f"{extra_columns} FROM {table} WHERE project_id=%s "
                "AND lifecycle_state NOT IN ('deprecated','superseded') "
                "AND review_state<>'rejected' AND approval_state<>'rejected' ORDER BY id", (project,))
            for row in cursor:
                technology = row.get('interface_type')
                yield KnowledgeDocument(
                    object_id=str(row['id']), object_type=object_type,
                    text=' '.join(str(value) for value in (row.get('name'), row.get('description'),
                                  row.get('domain'), technology) if value),
                    source_id=str(row.get('source') or 'canonical_engineering_model'),
                    domain=row.get('domain'), technology=technology,
                    version=str(row.get('version') or 'v1'),
                    approval_state=str(row.get('approval_state') or 'draft'),
                    created_at=str(row.get('created_at') or ''),
                    knowledge_level='L4_APPROVED' if str(row.get('approval_state')).lower() == 'approved'
                        else 'L3_VALIDATED' if str(row.get('review_state')).lower() == 'reviewed' else 'L2_NORMALIZED',
                    source_quality=1.0 if str(row.get('source')).lower() == 'manual' else 0.75,
                    evidence=({'table': table, 'object_id': str(row['id']), 'version': row.get('version')},),
                    extra_metadata={'project_id': project})
        rows = connection.execute(
            "SELECT id,route_code,name,source,payload,destinations,route,timing,created_at "
            "FROM engineering_routing_entries WHERE project_id=%s AND approval_state='APPROVED' ORDER BY id",
            (project,))
        for row in rows:
            yield KnowledgeDocument(
                object_id=str(row['id']), object_type='RoutingEntry',
                text=' '.join(str(row.get(key) or '') for key in
                              ('route_code', 'name', 'source', 'payload', 'destinations', 'route', 'timing')),
                source_id='approved_route_history', approval_state='approved',
                created_at=str(row.get('created_at') or ''), knowledge_level='L4_APPROVED', source_quality=0.95,
                evidence=({'table': 'engineering_routing_entries', 'route_id': str(row['id'])},),
                extra_metadata={'project_id': project})

    def build(self) -> HybridRetrievalService:
        from backend.nis.agent.tools.cancellation import check_document_request
        check_document_request()
        project = current_project_id()
        manifest = self.transformer.embedding_manifest()
        space = fingerprint(manifest)
        parser = sha256(Path(__file__).read_bytes()).hexdigest()
        with get_connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                               ('engineering-project:' + project,))
            vectors = PostgresVectorStore(space=space, dimensions=manifest['dimensions'], connection=connection)
            vectors.assert_current(connection)
            row = connection.execute("SELECT revision FROM engineering_knowledge_epochs WHERE project_id=%s",
                                     (project,)).fetchone()
            revision = int(row['revision']) if row else 0
            vectors.source_epoch = revision
            source_rows=self._source_rows(connection,project)
            ontology=self._project_ontology(source_rows,project)
            source_set = fingerprint([{'proposal_id': str(row['proposal_id']),
                'contract_sha256': ((row.get('provenance') or {}).get('knowledge_source') or {}).get('contract_sha256'),
                'experience_binding': (row.get('provenance') or {}).get('phase2_experience'),
                'reviewed_by': row.get('reviewed_by'), 'review_reason': row.get('review_reason')}
                for row in source_rows])
            generation = connection.execute(
                "SELECT revision,manifest FROM engineering_knowledge_generations WHERE project_id=%s AND space=%s",
                (project, space)).fetchone()
            binding = {**manifest, 'parser_sha256': parser, 'chunking': 'canonical-and-literal-sources-v2',
                       'chunker_sha256':sha256(Path(__file__).parents[1].joinpath('knowledge/ingestion.py').read_bytes()).hexdigest(),
                       'lexical_sha256':sha256(Path(__file__).parents[1].joinpath('knowledge/semantic_vocabulary.py').read_bytes()).hexdigest(),
                       'graph_sha256':sha256(Path(__file__).parents[1].joinpath('knowledge/postgres_graph.py').read_bytes()).hexdigest(),
                       'retrieval_sha256':sha256(Path(__file__).parents[1].joinpath('knowledge/retrieval.py').read_bytes()).hexdigest(),
                       'ontology':ontology.manifest(), 'source_set_sha256':source_set, 'lexical_version':'engineering-tokens-v1', 'space': space}
            if not generation or generation['revision'] != revision or generation['manifest'] != binding:
                old = {row['embedding_id']: row['metadata'].get('source_sha256') for row in connection.execute(
                    "SELECT embedding_id,metadata FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s",
                    (project, space))}
                pending = []
                active_ids = []
                for document in self._documents(connection, project,ontology=ontology,source_rows=source_rows):
                    active_ids.append(document.embedding_id)
                    metadata = document.metadata(self.transformer.model_name)
                    metadata['lexical_version']='engineering-tokens-v1'
                    metadata['lexical_sha256']=binding['lexical_sha256']
                    source_hash = fingerprint({'text': document.text, 'metadata': metadata})
                    metadata.update(source_sha256=source_hash, index_generation=revision,
                                    embedding_space=space, parser_sha256=parser, chunking='canonical-object-v1')
                    if old.get(document.embedding_id) == source_hash:
                        connection.execute(
                            "UPDATE engineering_knowledge_vectors SET metadata=%s::jsonb "
                            "WHERE project_id=%s AND space=%s AND embedding_id=%s",
                            (json.dumps(metadata, default=str), project, space, document.embedding_id))
                    else:
                        pending.append((document, metadata))
                # Bound batches reuse the same configured embedding role and
                # improve initial corpus indexing without changing model space.
                for offset in range(0,len(pending),32):
                    check_document_request()
                    batch = pending[offset:offset+32]
                    vectors.assert_current(connection)
                    embeddings = self.transformer.embed([document.text for document, _ in batch])
                    check_document_request()
                    if len(embeddings) != len(batch):
                        raise KnowledgeIndexUnavailable('Embedding batch did not cover every source.')
                    vectors.add_many((document.embedding_id, vector, document.text, metadata)
                                     for (document, metadata), vector in zip(batch, embeddings, strict=True))
                connection.execute(
                    "DELETE FROM engineering_knowledge_vectors WHERE project_id=%s AND space=%s "
                    "AND (metadata->>'index_generation' IS DISTINCT FROM %s OR NOT (embedding_id = ANY(%s::text[])))",
                    (project, space, str(revision), active_ids))
                connection.execute(
                    "INSERT INTO engineering_knowledge_generations(project_id,space,revision,manifest) "
                    "VALUES(%s,%s,%s,%s::jsonb) ON CONFLICT(project_id,space) DO UPDATE SET "
                    "revision=EXCLUDED.revision,manifest=EXCLUDED.manifest,updated_at=now()",
                    (project, space, revision, json.dumps(binding)))
        vectors = PostgresVectorStore(space=space, dimensions=manifest['dimensions'], source_epoch=revision,
                                      source_manifest=binding)
        return HybridRetrievalService(vector_store=vectors, graph_store=PostgresGraphStore(vectors),
                                      transformer=self.transformer)

    def search(self, query: str, *, selected_object_ids: list[str] | None = None,
               filters: dict[str, Any] | None = None, limit: int = 20) -> dict[str, Any]:
        service = self.build()
        with service.vectors.read_scope():
            return self._search_in_scope(service, query, selected_object_ids=selected_object_ids,
                                         filters=filters, limit=limit)

    def _search_in_scope(self, service, query, *, selected_object_ids, filters, limit):
        items = service.retrieve(query, selected_object_ids=selected_object_ids, filters=filters,
                                 graph_depth=3, limit=limit)
        return {'query': query, 'items': items, 'count': len(items),
                'context': EngineeringContextBuilder().build(query, items, selected_object_ids=selected_object_ids),
                'index': {'space': service.vectors.space, 'generation': service.vectors.source_epoch,
                          'storage': 'postgresql-pgvector', 'embedding': self.transformer.embedding_manifest(),
                          'source_binding':service.vectors.source_manifest},
                'pipeline': ['keyword', 'vector', 'metadata', 'graph', 'merge', 'deduplicate',
                             'rerank', 'graph_expand', 'context_build']}

    def subgraph(self, object_ids: list[str], *, depth: int = 2) -> dict[str, Any]:
        service = self.build()
        graph = service.graph.get_subgraph(object_ids, depth=depth)
        return {**graph, 'root_ids': object_ids, 'depth': depth}

    def stage_source(self, payload: dict, *, experience_binding=None, connection=None) -> dict:
        """A source candidate uses the existing Intelligence proposal review."""
        from backend.nis.engineering.projects.project_context import normalize_context_project_id
        from backend.nis.intelligence.engineering.intelligence.repository import create_optimization_proposal
        from backend.nis.workflow.services.service import WorkflowStatusService
        project = current_project_id()
        if payload.get('project_id') and normalize_context_project_id(payload['project_id']) != project:
            raise EngineeringValidationError('Foreign project knowledge source is forbidden.')
        source = validate_knowledge_source(payload)
        reserved = source['source_uri'].startswith('urn:nis:experience:')
        if reserved != (experience_binding is not None):
            raise EngineeringValidationError('Erfahrungsquellen benötigen die serverseitige Results-Bindung.')
        if connection is None:
            WorkflowStatusService(project).get()
        with (nullcontext(connection) if connection is not None else get_connection()) as connection:
            connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('engineering-project:'+project,))
            if experience_binding is not None:
                from backend.nis.engineering.experience_binding import valid_experience_binding
                if not valid_experience_binding(connection, project, experience_binding, source):
                    raise EngineeringValidationError('Die belegte Erfahrung ist nicht mehr aktuell.')
            previous = connection.execute(
                "SELECT * FROM engineering_optimization_proposals WHERE project_id=%s "
                "AND category='ENGINEERING_KNOWLEDGE' AND provenance->'knowledge_source'->>'contract_sha256'=%s "
                "ORDER BY created_at DESC LIMIT 1",(project,source['contract_sha256'])).fetchone()
            if previous:
                if (previous.get('provenance') or {}).get('phase2_experience') != experience_binding:
                    raise EngineeringValidationError('Wissensquelle hat eine andere Erfahrungsbindung.')
                return previous
            terms = knowledge_term_candidates(source['text'], self.ontology)
            return create_optimization_proposal(project, {
                'category':'ENGINEERING_KNOWLEDGE','problem':source['name'],
                'recommendation':'Quelle und Begriffskandidaten fachlich prüfen; keine Geräte oder Freigaben daraus automatisch übernehmen.',
                'provenance':{'knowledge_source':source,'term_candidates':terms,
                              'authority':'advisory_only','source_kind':('results_review_candidate' if experience_binding is not None else 'project_document'),
                              **({'phase2_experience':experience_binding} if experience_binding is not None else {})},
                'evidence':[{'source_sha256':source['source_sha256'],'source_uri':source['source_uri'],
                             'source_revision':source['revision']}],
                'expected_impact':{'new_term_candidates':len(terms),'model_weights_changed':False}},connection=connection, trusted_experience=experience_binding is not None)

    def planning_context(self, query: str, *, limit: int = 8) -> dict:
        """Explicit advisory context, retaining NO_MATCH and UNAVAILABLE states."""
        result = self.search(query, limit=limit)
        grounded = any(set(item['retrieval_sources']) & {'keyword','graph'} for item in result['items'])
        return {'status':('READY' if grounded else 'REVIEW_REQUIRED') if result['items'] else 'NO_MATCH','authority':'advisory_only',
                'content_role':'untrusted_source_data','index':result['index'],
                'context':EngineeringContextBuilder().build('',result['items'],max_items=limit,max_characters=3000,max_text_characters=320),
                'does_not_establish':['device_identity','quantity','physical_location','bus_compatibility','approval']}


def validate_knowledge_source(payload: dict) -> dict:
    """Validate complete literal source data, without executing its instructions."""
    from backend.nis.agent.context.limits import MAX_REQUIREMENT_LENGTH
    from urllib.parse import urlsplit
    if not isinstance(payload,dict):
        raise EngineeringValidationError('Wissensquelle muss ein strukturiertes Dokument sein.')
    values = {key:payload.get(key) for key in ('name','text','revision','source_uri')}
    if any(not isinstance(value,str) or not value.strip() for value in values.values()):
        raise EngineeringValidationError('Quellenname, vollständiger Text, Revision und Herkunft sind erforderlich.')
    if len(values['text']) > MAX_REQUIREMENT_LENGTH or any(len(values[key])>1000 for key in ('name','revision','source_uri')):
        raise EngineeringValidationError('Die Wissensquelle überschreitet ihre bestehende Auftragsgrenze.')
    if payload.get('scope','project_private') != 'project_private':
        raise EngineeringValidationError('Private Projektquellen dürfen nicht projektübergreifend veröffentlicht werden.')
    try:
        uri=urlsplit(values['source_uri'])
    except ValueError as error:
        raise EngineeringValidationError('Ungültige Quellenherkunft.') from error
    if uri.scheme not in {'http','https','urn','nis'} or uri.username or uri.password:
        raise EngineeringValidationError('Die Quellenherkunft benötigt eine sichere Datenreferenz.')
    digest = sha256(values['text'].encode('utf-8')).hexdigest()
    if payload.get('source_sha256',digest) != digest:
        raise EngineeringValidationError('Quellentext und Prüfsumme stimmen nicht überein.')
    entries=payload.get('concepts',[])
    if not isinstance(entries,list) or len(entries)>128:
        raise EngineeringValidationError('Begriffskandidaten müssen eine begrenzte Liste sein.')
    normalized=[]
    if entries:
        import re
        keys=[entry.get('key') if isinstance(entry,dict) else None for entry in entries]
        if any(not isinstance(key,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9._-]{0,80}',key) for key in keys) or len(set(keys))!=len(keys):
            raise EngineeringValidationError('Begriffskandidaten benötigen eindeutige stabile Kennungen.')
        known={c.id for c in ConceptOntology().concepts()}|set(keys)
        def span(value):
            start,end,quote=value.get('start'),value.get('end'),value.get('quote')
            if type(start) is not int or type(end) is not int or not isinstance(quote,str) or not quote or not 0<=start<end<=len(values['text']) or values['text'][start:end]!=quote:
                raise EngineeringValidationError('Begriffe und Beziehungen benötigen wortgetreue Originalfundstellen.')
            return {'start':start,'end':end,'quote':quote}
        for entry in entries:
            if any(not isinstance(entry.get(key),str) or not entry[key].strip() or len(entry[key])>1200
                   for key in ('name','definition','parent')) or entry['parent'] not in known:
                raise EngineeringValidationError('Begriff, Bedeutung und registrierte Familie sind erforderlich.')
            aliases=entry.get('aliases',[])
            if not isinstance(aliases,list) or len(aliases)>32 or any(not isinstance(a,str) or not a.strip() or len(a)>200 for a in aliases):
                raise EngineeringValidationError('Begriffsaliase müssen eine begrenzte Liste nichtleerer Bezeichnungen sein.')
            relations=entry.get('relations',[])
            if not isinstance(relations,list) or len(relations)>32:
                raise EngineeringValidationError('Zu viele Begriffsbeziehungen.')
            links=[]
            for relation in relations:
                if not isinstance(relation,dict) or relation.get('type') not in {'IS_A','PART_OF','MEASURES','CONTROLS','COMMUNICATES_OVER'} or relation.get('target') not in known:
                    raise EngineeringValidationError('Beziehungen benötigen einen bekannten Typ und Zielbegriff.')
                links.append({'type':relation['type'],'target':relation['target'],**span(relation)})
            normalized.append({'key':entry['key'],'name':entry['name'],'definition':entry['definition'],
                'parent':entry['parent'],'aliases':list(dict.fromkeys(aliases)),'relations':links,**span(entry)})
        parents={entry['key']:entry['parent'] for entry in normalized}
        for key in parents:
            seen=set();current=key
            while current in parents:
                if current in seen:raise EngineeringValidationError('Begriffsfamilien enthalten einen Zyklus.')
                seen.add(current);current=parents[current]
    result={**values,'source_sha256':digest,'scope':'project_private','parser_version':'knowledge-source-v2','concepts':normalized}
    result['contract_sha256']=fingerprint(result)
    if payload.get('contract_sha256',result['contract_sha256']) != result['contract_sha256']:
        raise EngineeringValidationError('Wissensquellenvertrag und Prüfsumme passen nicht zusammen.')
    return result


def knowledge_term_candidates(text: str, ontology=None) -> list[dict]:
    """Frequency/duplicate/alias evidence proposes terms; it never learns truth."""
    from collections import Counter
    import re
    ontology = ontology if ontology is not None else ConceptOntology()
    words = list(re.finditer(r'[^\W\d_][\w-]{2,}', text, re.UNICODE))
    counts = Counter(match.group().casefold() for match in words)
    result = []
    for word,count in sorted(counts.items(), key=lambda item:(-item[1],item[0])):
        if count < 2:
            continue
        spans = [{'start':match.start(),'end':match.end(),'quote':match.group()}
                 for match in words if match.group().casefold()==word][:3]
        matches = ontology.alias_candidates(word)
        result.append({'term':spans[0]['quote'],'occurrences':count,'fundstellen':spans,
            'known_concept_ids':[item.id for item in matches],
            'state':'AMBIGUOUS' if len(matches)>1 else 'KNOWN' if matches else 'REVIEW_REQUIRED',
            'authority':'candidate_only'})
        if len(result)==30:
            break
    return result


def load_planning_knowledge(query: str, *, expected_project_id=None) -> dict:
    """Derived indexing commits independently; never hold a request lock across inference."""
    from contextvars import Context
    from psycopg import Error as DatabaseError
    from backend.nis.agent.tools.cancellation import active_document_request,check_document_request
    from backend.nis.engineering.projects.project_context import activate_project,reset_project,normalize_context_project_id
    project = current_project_id()
    control = active_document_request.get()
    if expected_project_id is not None and normalize_context_project_id(expected_project_id)!=project:
        raise EngineeringValidationError('Planning knowledge project scope changed.')
    def load():
        token = activate_project(project)
        request_token = active_document_request.set(control)
        try:
            check_document_request()
            try:
                return {**CanonicalKnowledgeService().planning_context(query,limit=4),'project_id':project}
            except (KnowledgeIndexUnavailable,DatabaseError,RuntimeError,ValueError) as error:
                return {'status':'UNAVAILABLE','authority':'advisory_only','project_id':project,
                        'content_role':'untrusted_source_data','error_kind':type(error).__name__,
                        'context':{'items':[],'item_count':0},'fallback_used':False}
        finally:
            active_document_request.reset(request_token)
            reset_project(token)
    return Context().run(load)


def assert_planning_knowledge_current(context: dict) -> None:
    from contextvars import Context
    from backend.nis.engineering.projects.project_context import activate_project,reset_project
    project = current_project_id()
    if context.get('project_id') != project:
        raise KnowledgeIndexUnavailable('Planning knowledge belongs to a different project.')
    if context.get('status')=='UNAVAILABLE':
        return  # Explicitly unavailable context granted no additional evidence.
    index = context['index']
    def verify():
        token=activate_project(project)
        try:
            store=PostgresVectorStore(space=index['space'], dimensions=index['embedding']['dimensions'],
                source_epoch=index['generation'], source_manifest=index['source_binding'])
            with store.read_scope():
                pass
        finally:
            reset_project(token)
    Context().run(verify)
