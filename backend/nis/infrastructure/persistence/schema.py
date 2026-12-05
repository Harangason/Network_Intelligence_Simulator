"""Versioniertes Postgres-Schema fuer das kanonische Engineering-Modell."""

from __future__ import annotations

from collections.abc import Iterable

SCHEMA_VERSION = 33
MIGRATION_LOCK_ID = 1_947_042_611


MIGRATION_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS engineering_schema_migrations (
        version INTEGER PRIMARY KEY,
        applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_hardware_nodes (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        device_type TEXT NOT NULL DEFAULT 'GenericDevice',
        device_class INTEGER NOT NULL DEFAULT 1 CHECK (device_class BETWEEN 0 AND 4),
        device_typing TEXT NOT NULL DEFAULT 'Basic Communication Device',
        data_complexity TEXT NOT NULL DEFAULT 'SERVICE_DATA',
        classification_status TEXT NOT NULL DEFAULT 'UNKNOWN'
            CHECK (classification_status IN ('UNKNOWN', 'PROPOSED', 'CONFIRMED', 'REVIEW_REQUIRED')),
        capability_profile_ref TEXT,
        identity JSONB NOT NULL DEFAULT '{}'::jsonb,
        product_information JSONB NOT NULL DEFAULT '{}'::jsonb,
        hardware_information JSONB NOT NULL DEFAULT '{}'::jsonb,
        software_information JSONB NOT NULL DEFAULT '{}'::jsonb,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_functions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        hardware_node_id UUID REFERENCES engineering_hardware_nodes(id) ON DELETE SET NULL,
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_hardware_interfaces (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        hardware_node_id UUID NOT NULL REFERENCES engineering_hardware_nodes(id) ON DELETE CASCADE,
        technology TEXT NOT NULL,
        controller_ref TEXT,
        physical_port_ref TEXT,
        channel_index INTEGER CHECK (channel_index IS NULL OR channel_index > 0),
        network_ref TEXT,
        bitrate DOUBLE PRECISION CHECK (bitrate IS NULL OR bitrate > 0),
        data_bitrate DOUBLE PRECISION CHECK (data_bitrate IS NULL OR data_bitrate > 0),
        capabilities JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'UNMAPPED'
            CHECK (status IN ('CONFIGURED', 'UNMAPPED', 'ACTIVE', 'OUTDATED', 'OVERLOADED', 'ERROR')),
        message_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
        static_load DOUBLE PRECISION CHECK (static_load IS NULL OR static_load >= 0),
        runtime_load DOUBLE PRECISION CHECK (runtime_load IS NULL OR runtime_load >= 0),
        target_load_limit DOUBLE PRECISION CHECK (target_load_limit IS NULL OR target_load_limit >= 0),
        warning_load_limit DOUBLE PRECISION CHECK (warning_load_limit IS NULL OR warning_load_limit >= 0),
        hard_load_limit DOUBLE PRECISION CHECK (hard_load_limit IS NULL OR hard_load_limit >= 0),
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_interfaces (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        hardware_node_id UUID REFERENCES engineering_hardware_nodes(id) ON DELETE SET NULL,
        function_id UUID REFERENCES engineering_functions(id) ON DELETE SET NULL,
        interface_type TEXT NOT NULL,
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_messages (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        interface_id UUID REFERENCES engineering_interfaces(id) ON DELETE SET NULL,
        message_id_hex TEXT,
        direction TEXT CHECK (direction IS NULL OR direction IN ('rx', 'tx', 'bidirectional')),
        cycle_ms DOUBLE PRECISION CHECK (cycle_ms IS NULL OR cycle_ms > 0),
        dlc INTEGER CHECK (dlc IS NULL OR dlc >= 0),
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_signals (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        message_id UUID REFERENCES engineering_messages(id) ON DELETE SET NULL,
        display_name TEXT,
        start_bit INTEGER CHECK (start_bit IS NULL OR start_bit >= 0),
        length_bits INTEGER CHECK (length_bits IS NULL OR length_bits > 0),
        byte_order TEXT CHECK (byte_order IS NULL OR byte_order IN ('little_endian', 'big_endian')),
        data_type TEXT,
        factor DOUBLE PRECISION,
        offset_value DOUBLE PRECISION,
        unit TEXT,
        min_value DOUBLE PRECISION,
        max_value DOUBLE PRECISION,
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        semantic JSONB NOT NULL DEFAULT '{}'::jsonb,
        data JSONB NOT NULL DEFAULT '{}'::jsonb,
        communication JSONB NOT NULL DEFAULT '{}'::jsonb,
        quality JSONB NOT NULL DEFAULT '{}'::jsonb,
        protocol_bindings JSONB NOT NULL DEFAULT '[]'::jsonb,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_relations (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        relation_type TEXT NOT NULL,
        source_type TEXT NOT NULL,
        source_id UUID NOT NULL,
        target_type TEXT NOT NULL,
        target_id UUID NOT NULL,
        attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
        source TEXT NOT NULL DEFAULT 'manual',
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed',
        approval_state TEXT NOT NULL DEFAULT 'pending',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        UNIQUE (relation_type, source_type, source_id, target_type, target_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_object_versions (
        id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL DEFAULT 'default',
        object_type TEXT NOT NULL,
        object_id UUID NOT NULL,
        version INTEGER NOT NULL,
        snapshot JSONB NOT NULL,
        change_summary TEXT,
        changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        changed_by TEXT,
        UNIQUE (object_type, object_id, version)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_ai_proposals (
        proposal_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        proposal_type TEXT NOT NULL,
        target_object JSONB NOT NULL DEFAULT '{}'::jsonb,
        prompt TEXT NOT NULL,
        model TEXT,
        model_version TEXT,
        retrieved_context JSONB NOT NULL DEFAULT '[]'::jsonb,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        proposed_objects JSONB NOT NULL DEFAULT '[]'::jsonb,
        validation_results JSONB NOT NULL DEFAULT '[]'::jsonb,
        status TEXT NOT NULL DEFAULT 'AI_GENERATED'
            CHECK (status IN ('AI_GENERATED', 'DRAFT', 'READY_FOR_REVIEW',
                'PARTIALLY_APPROVED', 'APPROVED', 'REJECTED', 'SUPERSEDED')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_eng_nodes_domain ON engineering_hardware_nodes(domain)",
    "CREATE INDEX IF NOT EXISTS idx_eng_functions_node ON engineering_functions(hardware_node_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_hardware_interfaces_node ON engineering_hardware_interfaces(hardware_node_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_hardware_interfaces_project ON engineering_hardware_interfaces(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_hardware_interfaces_network ON engineering_hardware_interfaces(project_id, network_ref)",
    "ALTER TABLE engineering_interfaces ADD COLUMN IF NOT EXISTS function_id UUID REFERENCES engineering_functions(id) ON DELETE SET NULL",
    "ALTER TABLE engineering_messages ADD COLUMN IF NOT EXISTS hardware_interface_id UUID REFERENCES engineering_hardware_interfaces(id) ON DELETE SET NULL",
    "CREATE INDEX IF NOT EXISTS idx_eng_interfaces_node ON engineering_interfaces(hardware_node_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_interfaces_function ON engineering_interfaces(function_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_messages_hardware_interface ON engineering_messages(hardware_interface_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_messages_interface ON engineering_messages(interface_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_signals_message ON engineering_signals(message_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_relations_source ON engineering_relations(source_type, source_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_relations_target ON engineering_relations(target_type, target_id)",
    "CREATE INDEX IF NOT EXISTS idx_eng_proposals_status ON engineering_ai_proposals(status, created_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS engineering_routing_entries (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        route_code TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0),
        supersedes_id UUID REFERENCES engineering_routing_entries(id) ON DELETE SET NULL,
        name TEXT NOT NULL,
        description TEXT,
        source JSONB NOT NULL,
        payload JSONB NOT NULL DEFAULT '{}'::jsonb,
        destinations JSONB NOT NULL DEFAULT '[]'::jsonb,
        route JSONB NOT NULL DEFAULT '{}'::jsonb,
        timing JSONB NOT NULL DEFAULT '{}'::jsonb,
        routing_policy JSONB NOT NULL DEFAULT '{}'::jsonb,
        validation JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'DRAFT'
            CHECK (status IN ('DRAFT', 'PENDING_CONFIRMATION', 'READY_FOR_REVIEW',
                'APPROVED', 'RELEASED', 'REJECTED', 'CONFLICT', 'SUPERSEDED',
                'DEPRECATED', 'OUTDATED')),
        origin TEXT NOT NULL DEFAULT 'MANUAL'
            CHECK (origin IN ('MANUAL', 'IMPORTED', 'AI_GENERATED', 'AI_MODIFIED',
                'DERIVED', 'NETWORK_EDITOR')),
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'UNREVIEWED'
            CHECK (review_state IN ('UNREVIEWED', 'IN_REVIEW', 'REVIEWED', 'REJECTED')),
        approval_state TEXT NOT NULL DEFAULT 'PENDING'
            CHECK (approval_state IN ('PENDING', 'APPROVED', 'REJECTED')),
        source_id TEXT,
        source_version TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT,
        approved_at TIMESTAMPTZ,
        approved_by TEXT,
        UNIQUE (route_code, revision)
    )
    """,
    "ALTER TABLE engineering_routing_entries DROP CONSTRAINT IF EXISTS engineering_routing_entries_status_check",
    """
    ALTER TABLE engineering_routing_entries
    ADD CONSTRAINT engineering_routing_entries_status_check
    CHECK (status IN ('DRAFT', 'PENDING_CONFIRMATION', 'READY_FOR_REVIEW',
        'APPROVED', 'RELEASED', 'REJECTED', 'CONFLICT', 'SUPERSEDED',
        'DEPRECATED', 'OUTDATED'))
    """,
    "ALTER TABLE engineering_routing_entries DROP CONSTRAINT IF EXISTS engineering_routing_entries_origin_check",
    """
    ALTER TABLE engineering_routing_entries
    ADD CONSTRAINT engineering_routing_entries_origin_check
    CHECK (origin IN ('MANUAL', 'IMPORTED', 'AI_GENERATED', 'AI_MODIFIED',
        'DERIVED', 'NETWORK_EDITOR'))
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_routing_proposals (
        proposal_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        prompt TEXT NOT NULL,
        target_objects JSONB NOT NULL DEFAULT '[]'::jsonb,
        generated_routes JSONB NOT NULL DEFAULT '[]'::jsonb,
        retrieved_context JSONB NOT NULL DEFAULT '[]'::jsonb,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        validation_results JSONB NOT NULL DEFAULT '[]'::jsonb,
        model TEXT,
        model_version TEXT,
        status TEXT NOT NULL DEFAULT 'AI_GENERATED'
            CHECK (status IN ('AI_GENERATED', 'DRAFT', 'VALIDATED', 'READY_FOR_REVIEW',
                'PARTIALLY_APPROVED', 'APPROVED', 'REJECTED', 'SUPERSEDED')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_routing_rules (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        condition JSONB NOT NULL,
        action JSONB NOT NULL,
        priority TEXT NOT NULL DEFAULT 'NORMAL',
        status TEXT NOT NULL DEFAULT 'DRAFT',
        version INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_routing_audit (
        id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL DEFAULT 'default',
        route_id UUID,
        action TEXT NOT NULL,
        actor TEXT,
        agent TEXT,
        model TEXT,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        before_state JSONB,
        after_state JSONB,
        reason TEXT,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_routing_status ON engineering_routing_entries(status, approval_state, modified_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_routing_source_node ON engineering_routing_entries((source ->> 'node_id'))",
    "CREATE INDEX IF NOT EXISTS idx_routing_proposals_status ON engineering_routing_proposals(status, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_routing_audit_route ON engineering_routing_audit(route_id, occurred_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS engineering_workflow_projects (
        project_id TEXT PRIMARY KEY,
        active_step TEXT NOT NULL DEFAULT 'engineering_model',
        versions JSONB NOT NULL DEFAULT '{}'::jsonb,
        statuses JSONB NOT NULL DEFAULT '{}'::jsonb,
        stale_reasons JSONB NOT NULL DEFAULT '{}'::jsonb,
        context JSONB NOT NULL DEFAULT '{}'::jsonb,
        parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
        topology JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE TABLE IF NOT EXISTS engineering_deleted_projects (project_id TEXT PRIMARY KEY, deleted_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    """
    CREATE TABLE IF NOT EXISTS engineering_topology_layouts (
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        topology_key TEXT NOT NULL,
        layout_version INTEGER NOT NULL CHECK (layout_version > 0),
        node_id TEXT NOT NULL,
        x DOUBLE PRECISION NOT NULL,
        y DOUBLE PRECISION NOT NULL,
        width DOUBLE PRECISION,
        height DOUBLE PRECISION,
        ports JSONB NOT NULL DEFAULT '{}'::jsonb,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (project_id, topology_key, layout_version, node_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_topology_layouts_lookup ON engineering_topology_layouts(project_id, topology_key, layout_version)",
    """
    CREATE TABLE IF NOT EXISTS engineering_analysis_snapshots (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        analysis_type TEXT NOT NULL,
        source_versions JSONB NOT NULL,
        input_data JSONB NOT NULL DEFAULT '{}'::jsonb,
        results JSONB NOT NULL DEFAULT '{}'::jsonb,
        findings JSONB NOT NULL DEFAULT '[]'::jsonb,
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'COMPLETE',
        is_outdated BOOLEAN NOT NULL DEFAULT FALSE,
        outdated_reason TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_simulation_snapshots (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        source_versions JSONB NOT NULL,
        validation_snapshot_id UUID REFERENCES engineering_analysis_snapshots(id) ON DELETE RESTRICT,
        configuration JSONB NOT NULL,
        calculated_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'READY',
        job_id TEXT,
        is_outdated BOOLEAN NOT NULL DEFAULT FALSE,
        outdated_reason TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_workflow_events (
        id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        step TEXT NOT NULL,
        event_type TEXT NOT NULL,
        reason TEXT,
        source_versions JSONB NOT NULL DEFAULT '{}'::jsonb,
        actor TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_optimization_proposals (
        proposal_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        source_snapshot_id UUID REFERENCES engineering_analysis_snapshots(id) ON DELETE SET NULL,
        category TEXT NOT NULL,
        problem TEXT NOT NULL,
        affected_objects JSONB NOT NULL DEFAULT '[]'::jsonb,
        recommendation TEXT NOT NULL,
        expected_impact JSONB NOT NULL DEFAULT '{}'::jsonb,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
        graph_context JSONB NOT NULL DEFAULT '[]'::jsonb,
        rag_context JSONB NOT NULL DEFAULT '[]'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        priority INTEGER NOT NULL DEFAULT 50 CHECK (priority BETWEEN 0 AND 100),
        implementation_effort TEXT NOT NULL DEFAULT 'MEDIUM',
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'PROPOSED'
            CHECK (status IN ('PROPOSED', 'UNDER_REVIEW', 'ACCEPTED', 'REJECTED',
                'APPLIED_AS_DRAFT', 'SUPERSEDED')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        reviewed_by TEXT,
        review_reason TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_intelligence_issue_reviews (
        issue_review_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        issue_key TEXT NOT NULL,
        issue_code TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'APPROVED'
            CHECK (status IN ('APPROVED', 'REJECTED')),
        note TEXT,
        reviewed_by TEXT,
        reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE(project_id, issue_key)
    )
    """,
    "ALTER TABLE engineering_simulation_snapshots ADD COLUMN IF NOT EXISTS result JSONB NOT NULL DEFAULT '{}'::jsonb",
    "CREATE INDEX IF NOT EXISTS idx_workflow_analysis_latest ON engineering_analysis_snapshots(project_id, analysis_type, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_workflow_simulations_latest ON engineering_simulation_snapshots(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_workflow_events_project ON engineering_workflow_events(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_optimization_proposals_project ON engineering_optimization_proposals(project_id, status, priority DESC, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_intelligence_issue_reviews_project ON engineering_intelligence_issue_reviews(project_id, issue_code, object_type, object_id)",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_functions ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_functions ADD COLUMN IF NOT EXISTS configuration JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_hardware_interfaces ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_interfaces ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_messages ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_signals ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_relations ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_object_versions ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_ai_proposals ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_routing_entries ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_routing_proposals ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_routing_rules ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "ALTER TABLE engineering_routing_audit ADD COLUMN IF NOT EXISTS project_id TEXT NOT NULL DEFAULT 'default'",
    "CREATE INDEX IF NOT EXISTS idx_eng_nodes_project ON engineering_hardware_nodes(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_functions_project ON engineering_functions(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_interfaces_project ON engineering_interfaces(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_messages_project ON engineering_messages(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_signals_project ON engineering_signals(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_relations_project ON engineering_relations(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_eng_proposals_project ON engineering_ai_proposals(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_routing_entries_project ON engineering_routing_entries(project_id, modified_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_routing_proposals_project ON engineering_routing_proposals(project_id, modified_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_routing_rules_project ON engineering_routing_rules(project_id, modified_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_routing_audit_project ON engineering_routing_audit(project_id, occurred_at DESC)",
    "ALTER TABLE engineering_relations DROP CONSTRAINT IF EXISTS engineering_relations_relation_type_source_type_source_id_t_key",
    "ALTER TABLE engineering_object_versions DROP CONSTRAINT IF EXISTS engineering_object_versions_object_type_object_id_version_key",
    "ALTER TABLE engineering_routing_entries DROP CONSTRAINT IF EXISTS engineering_routing_entries_route_code_revision_key",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conrelid = 'engineering_relations'::regclass
              AND conname = 'engineering_relations_project_unique'
        ) THEN
            ALTER TABLE engineering_relations
                ADD CONSTRAINT engineering_relations_project_unique
                UNIQUE (project_id, relation_type, source_type, source_id, target_type, target_id);
        END IF;
    END $$
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conrelid = 'engineering_object_versions'::regclass
              AND conname = 'engineering_object_versions_project_unique'
        ) THEN
            ALTER TABLE engineering_object_versions
                ADD CONSTRAINT engineering_object_versions_project_unique
                UNIQUE (project_id, object_type, object_id, version);
        END IF;
    END $$
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conrelid = 'engineering_routing_entries'::regclass
              AND conname = 'engineering_routing_entries_project_unique'
        ) THEN
            ALTER TABLE engineering_routing_entries
                ADD CONSTRAINT engineering_routing_entries_project_unique
                UNIQUE (project_id, route_code, revision);
        END IF;
    END $$
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_workloads (
        workload_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        parent_workload_id UUID REFERENCES engineering_workloads(workload_id) ON DELETE SET NULL,
        workload_type TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        prompt TEXT NOT NULL,
        domain TEXT,
        target_object TEXT NOT NULL,
        requested_total INTEGER NOT NULL CHECK (requested_total > 0),
        constraints JSONB NOT NULL DEFAULT '[]'::jsonb,
        dependencies JSONB NOT NULL DEFAULT '[]'::jsonb,
        validation_rules JSONB NOT NULL DEFAULT '[]'::jsonb,
        completion_criteria JSONB NOT NULL DEFAULT '[]'::jsonb,
        status TEXT NOT NULL DEFAULT 'RECEIVED'
            CHECK (status IN ('RECEIVED', 'PLANNING', 'IN_PROGRESS', 'VALIDATING',
                'INCOMPLETE', 'READY_FOR_REVIEW', 'COMPLETED', 'FAILED', 'BLOCKED',
                'NEEDS_REVIEW', 'PAUSED', 'CANCELED')),
        requested_count INTEGER NOT NULL DEFAULT 0,
        generated_count INTEGER NOT NULL DEFAULT 0,
        valid_count INTEGER NOT NULL DEFAULT 0,
        invalid_count INTEGER NOT NULL DEFAULT 0,
        duplicate_count INTEGER NOT NULL DEFAULT 0,
        missing_count INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        max_generation_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_generation_attempts > 0),
        metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
        findings JSONB NOT NULL DEFAULT '[]'::jsonb,
        created_objects JSONB NOT NULL DEFAULT '[]'::jsonb,
        agent TEXT,
        model TEXT,
        created_by TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_work_packages (
        work_package_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workload_id UUID NOT NULL REFERENCES engineering_workloads(workload_id) ON DELETE CASCADE,
        package_code TEXT NOT NULL,
        category TEXT NOT NULL,
        target_object TEXT NOT NULL,
        requested_count INTEGER NOT NULL CHECK (requested_count > 0),
        generated_count INTEGER NOT NULL DEFAULT 0,
        valid_count INTEGER NOT NULL DEFAULT 0,
        invalid_count INTEGER NOT NULL DEFAULT 0,
        duplicate_count INTEGER NOT NULL DEFAULT 0,
        missing_count INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        max_generation_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_generation_attempts > 0),
        status TEXT NOT NULL DEFAULT 'RECEIVED',
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        findings JSONB NOT NULL DEFAULT '[]'::jsonb,
        created_objects JSONB NOT NULL DEFAULT '[]'::jsonb,
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (workload_id, package_code)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_workload_objects (
        workload_object_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        workload_id UUID NOT NULL REFERENCES engineering_workloads(workload_id) ON DELETE CASCADE,
        work_package_id UUID NOT NULL REFERENCES engineering_work_packages(work_package_id) ON DELETE CASCADE,
        object_type TEXT NOT NULL,
        object_key TEXT NOT NULL,
        category TEXT NOT NULL,
        definition JSONB NOT NULL,
        validation_results JSONB NOT NULL DEFAULT '[]'::jsonb,
        is_valid BOOLEAN NOT NULL DEFAULT FALSE,
        is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
        duplicate_of TEXT,
        canonical_id UUID,
        proposal_id UUID REFERENCES engineering_ai_proposals(proposal_id) ON DELETE SET NULL,
        proposal_index INTEGER,
        review_state TEXT NOT NULL DEFAULT 'UNREVIEWED',
        approval_state TEXT NOT NULL DEFAULT 'PENDING',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (workload_id, object_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_workload_dependencies (
        workload_id UUID NOT NULL REFERENCES engineering_workloads(workload_id) ON DELETE CASCADE,
        dependency_workload_id UUID NOT NULL REFERENCES engineering_workloads(workload_id) ON DELETE CASCADE,
        required_status TEXT NOT NULL DEFAULT 'COMPLETED',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (workload_id, dependency_workload_id),
        CHECK (workload_id <> dependency_workload_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_workload_events (
        event_id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL DEFAULT 'default',
        workload_id UUID NOT NULL REFERENCES engineering_workloads(workload_id) ON DELETE CASCADE,
        work_package_id UUID REFERENCES engineering_work_packages(work_package_id) ON DELETE SET NULL,
        event_type TEXT NOT NULL,
        actor TEXT,
        agent TEXT,
        model TEXT,
        details JSONB NOT NULL DEFAULT '{}'::jsonb,
        occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_workloads_project ON engineering_workloads(project_id, updated_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_workloads_status ON engineering_workloads(project_id, status, updated_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_work_packages_workload ON engineering_work_packages(workload_id, package_code)",
    "CREATE INDEX IF NOT EXISTS idx_workload_objects_workload ON engineering_workload_objects(workload_id, category, is_valid)",
    "CREATE INDEX IF NOT EXISTS idx_workload_objects_proposal ON engineering_workload_objects(proposal_id, proposal_index)",
    "CREATE INDEX IF NOT EXISTS idx_workload_events_workload ON engineering_workload_events(workload_id, occurred_at DESC)",
    """
    CREATE TABLE IF NOT EXISTS engineering_signal_behaviors (
        behavior_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        signal_id UUID NOT NULL REFERENCES engineering_signals(id) ON DELETE CASCADE,
        behavior_type TEXT NOT NULL CHECK (behavior_type IN (
            'CONSTANT', 'STEP', 'RAMP', 'LINEAR', 'SINE', 'TRIANGLE',
            'SAWTOOTH', 'PULSE', 'RANDOM_WALK', 'BOUNDED_RANDOM',
            'STATE_DEPENDENT', 'FORMULA', 'LOOKUP_TABLE', 'EXTERNAL_SERIES'
        )),
        model_label TEXT NOT NULL DEFAULT 'GENERIC_ESTIMATE' CHECK (model_label IN (
            'PHYSICS_BASED', 'RULE_BASED', 'EMPIRICAL', 'SYNTHETIC', 'GENERIC_ESTIMATE'
        )),
        parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
        dependencies JSONB NOT NULL DEFAULT '[]'::jsonb,
        source TEXT NOT NULL DEFAULT 'manual',
        review_state TEXT NOT NULL DEFAULT 'reviewed',
        approval_state TEXT NOT NULL DEFAULT 'approved',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (project_id, signal_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_simulation_scenarios (
        scenario_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        mode TEXT NOT NULL DEFAULT 'NORMAL' CHECK (mode IN (
            'NORMAL', 'USER_DEFINED_FAULT', 'AI_GENERATED_FAULT', 'STRESS'
        )),
        duration_s DOUBLE PRECISION NOT NULL DEFAULT 1 CHECK (duration_s > 0),
        speed DOUBLE PRECISION NOT NULL DEFAULT 1 CHECK (speed > 0),
        seed BIGINT NOT NULL DEFAULT 42,
        trace_formats JSONB NOT NULL DEFAULT '["universal-jsonl"]'::jsonb,
        simulation_scope JSONB NOT NULL DEFAULT '{}'::jsonb,
        faults JSONB NOT NULL DEFAULT '[]'::jsonb,
        baseline_scenario_id UUID REFERENCES engineering_simulation_scenarios(scenario_id) ON DELETE SET NULL,
        source TEXT NOT NULL DEFAULT 'manual',
        review_state TEXT NOT NULL DEFAULT 'reviewed',
        approval_state TEXT NOT NULL DEFAULT 'approved',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_fault_proposals (
        proposal_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        scenario_id UUID REFERENCES engineering_simulation_scenarios(scenario_id) ON DELETE SET NULL,
        title TEXT NOT NULL,
        fault_scope TEXT NOT NULL CHECK (fault_scope IN ('SIGNAL', 'MESSAGE', 'NETWORK')),
        fault_type TEXT NOT NULL,
        target JSONB NOT NULL DEFAULT '{}'::jsonb,
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        rationale TEXT NOT NULL,
        evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
        model TEXT,
        status TEXT NOT NULL DEFAULT 'READY_FOR_REVIEW' CHECK (status IN (
            'AI_GENERATED', 'READY_FOR_REVIEW', 'APPROVED', 'REJECTED', 'SUPERSEDED'
        )),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        reviewed_by TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_trace_metadata (
        trace_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        job_id TEXT NOT NULL,
        scenario_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
        model_versions JSONB NOT NULL DEFAULT '{}'::jsonb,
        seed BIGINT NOT NULL,
        trace_formats JSONB NOT NULL DEFAULT '[]'::jsonb,
        artifact_paths JSONB NOT NULL DEFAULT '[]'::jsonb,
        trace_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (project_id, job_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_simulation_campaigns (
        campaign_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'RUNNING' CHECK (status IN ('RUNNING', 'COMPLETED', 'PARTIAL', 'FAILED', 'CANCELED')),
        total_runs INTEGER NOT NULL CHECK (total_runs > 0),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        completed_at TIMESTAMPTZ
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_simulation_campaign_runs (
        campaign_id UUID NOT NULL REFERENCES engineering_simulation_campaigns(campaign_id) ON DELETE CASCADE,
        job_id TEXT NOT NULL,
        seed BIGINT NOT NULL,
        scenario_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
        status TEXT NOT NULL DEFAULT 'queued',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY (campaign_id, job_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_signal_behaviors_project ON engineering_signal_behaviors(project_id, signal_id)",
    "CREATE INDEX IF NOT EXISTS idx_simulation_scenarios_project ON engineering_simulation_scenarios(project_id, modified_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_fault_proposals_review ON engineering_fault_proposals(project_id, status, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_trace_metadata_project ON engineering_trace_metadata(project_id, created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_simulation_campaigns_project ON engineering_simulation_campaigns(project_id, created_at DESC)",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS device_class INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS device_typing TEXT NOT NULL DEFAULT 'Basic Communication Device'",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS data_complexity TEXT NOT NULL DEFAULT 'SERVICE_DATA'",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS classification_status TEXT NOT NULL DEFAULT 'UNKNOWN'",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS capability_profile_ref TEXT",
    "CREATE INDEX IF NOT EXISTS idx_hardware_nodes_device_class ON engineering_hardware_nodes(project_id, device_class)",
    "CREATE INDEX IF NOT EXISTS idx_hardware_nodes_device_typing ON engineering_hardware_nodes(project_id, device_typing)",
    "ALTER TABLE engineering_simulation_scenarios ADD COLUMN IF NOT EXISTS description TEXT",
    "ALTER TABLE engineering_simulation_scenarios ADD COLUMN IF NOT EXISTS simulation_scope JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_simulation_scenarios ADD COLUMN IF NOT EXISTS initial_conditions JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_simulation_scenarios ADD COLUMN IF NOT EXISTS signal_profiles JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE engineering_simulation_scenarios ADD COLUMN IF NOT EXISTS expected_behavior JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_simulation_scenarios ADD COLUMN IF NOT EXISTS created_by TEXT",
    "ALTER TABLE engineering_fault_proposals ADD COLUMN IF NOT EXISTS expected_effect JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_fault_proposals ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1)",
    "ALTER TABLE engineering_fault_proposals ADD COLUMN IF NOT EXISTS origin TEXT NOT NULL DEFAULT 'AI_GENERATED' CHECK (origin IN ('USER', 'AI_GENERATED', 'PREDEFINED'))",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS simulation_id TEXT",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS scenario_id TEXT",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS scenario_type TEXT",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS engineering_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS duration_s DOUBLE PRECISION",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS networks JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE engineering_trace_metadata ADD COLUMN IF NOT EXISTS faults JSONB NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE engineering_ai_proposals ADD COLUMN IF NOT EXISTS engineering_contract JSONB NOT NULL DEFAULT '{}'::jsonb",
    """
    CREATE TABLE IF NOT EXISTS engineering_agent_audit (
        event_id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL,
        trace_id UUID NOT NULL,
        actor TEXT NOT NULL,
        event_type TEXT NOT NULL,
        tool_name TEXT NOT NULL,
        status TEXT NOT NULL,
        details JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_agent_audit_project ON engineering_agent_audit(project_id, event_id DESC)",
    "CREATE TABLE IF NOT EXISTS engineering_agent_conversations (project_id TEXT PRIMARY KEY, state JSONB NOT NULL DEFAULT '{}'::jsonb, modified_at TIMESTAMPTZ NOT NULL DEFAULT now())",
    "CREATE TABLE IF NOT EXISTS engineering_agent_responses (project_id TEXT NOT NULL, response_id TEXT NOT NULL, body JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY(project_id, response_id))",
    "CREATE INDEX IF NOT EXISTS idx_agent_responses_project_time ON engineering_agent_responses(project_id, created_at DESC)",
    "ALTER TABLE engineering_workloads DROP CONSTRAINT IF EXISTS engineering_workloads_status_check",
    "ALTER TABLE engineering_workloads ADD CONSTRAINT engineering_workloads_status_check CHECK (status IN ('RECEIVED','PLANNING','IN_PROGRESS','VALIDATING','REPAIRING','INCOMPLETE','READY_FOR_REVIEW','COMPLETED','FAILED','BLOCKED','NEEDS_REVIEW','PAUSED','CANCELED'))",
    "ALTER TABLE engineering_signal_behaviors DROP CONSTRAINT IF EXISTS engineering_signal_behaviors_behavior_type_check",
    "ALTER TABLE engineering_signal_behaviors ADD CONSTRAINT engineering_signal_behaviors_behavior_type_check CHECK (behavior_type IN ('CONSTANT','STEP','RAMP','LINEAR','SINE','TRIANGLE','SAWTOOTH','PULSE','RANDOM_WALK','BOUNDED_RANDOM','STATE_DEPENDENT','FORMULA','LOOKUP_TABLE','EXTERNAL_SERIES','PHYSICS_MODEL','STATE_MACHINE','STATUS_MODEL','FUNCTION_BLOCK'))",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS diagnostic_addressable BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS logical_node_address INTEGER CHECK (logical_node_address BETWEEN 0 AND 65535)",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS address_assignment_mode TEXT NOT NULL DEFAULT 'AUTO' CHECK (address_assignment_mode IN ('AUTO','MANUAL','IMPORTED','RESERVED'))",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS address_status TEXT NOT NULL DEFAULT 'UNASSIGNED' CHECK (address_status IN ('UNASSIGNED','PROPOSED','ASSIGNED','CONFLICT','RESERVED','OUTDATED','INVALID'))",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS address_namespace TEXT NOT NULL DEFAULT 'PROJECT'",
    "ALTER TABLE engineering_hardware_nodes ADD COLUMN IF NOT EXISTS address_provenance JSONB NOT NULL DEFAULT '{}'::jsonb",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_hardware_logical_address ON engineering_hardware_nodes(project_id, address_namespace, logical_node_address) WHERE logical_node_address BETWEEN 1 AND 65534 AND address_status NOT IN ('UNASSIGNED','INVALID')",
    """
    CREATE TABLE IF NOT EXISTS engineering_address_policies (
        project_id TEXT PRIMARY KEY REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        minimum_assignable INTEGER NOT NULL DEFAULT 1 CHECK (minimum_assignable BETWEEN 1 AND 65534),
        maximum_assignable INTEGER NOT NULL DEFAULT 65534 CHECK (maximum_assignable BETWEEN 1 AND 65534),
        reserved_ranges JSONB NOT NULL DEFAULT '[]'::jsonb,
        assignment_strategy TEXT NOT NULL DEFAULT 'LOWEST_FREE' CHECK (assignment_strategy IN ('SEQUENTIAL','LOWEST_FREE','DOMAIN_RANGE','DEVICE_CLASS_RANGE','MANUAL')),
        reuse_policy TEXT NOT NULL DEFAULT 'REUSE_RELEASED',
        domain_ranges JSONB NOT NULL DEFAULT '{}'::jsonb,
        device_class_ranges JSONB NOT NULL DEFAULT '{}'::jsonb,
        device_class_policy JSONB NOT NULL DEFAULT '{"0": false, "1": false, "2": false, "3": false, "4": true}'::jsonb,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT,
        CHECK (minimum_assignable <= maximum_assignable)
    )
    """,
    "ALTER TABLE engineering_address_policies ADD COLUMN IF NOT EXISTS domain_ranges JSONB NOT NULL DEFAULT '{}'::jsonb",
    "ALTER TABLE engineering_address_policies ADD COLUMN IF NOT EXISTS device_class_ranges JSONB NOT NULL DEFAULT '{}'::jsonb",
    """
    CREATE TABLE IF NOT EXISTS engineering_technology_address_bindings (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        hardware_node_id UUID NOT NULL REFERENCES engineering_hardware_nodes(id) ON DELETE CASCADE,
        logical_node_address INTEGER NOT NULL CHECK (logical_node_address BETWEEN 1 AND 65534),
        technology TEXT NOT NULL,
        technology_address TEXT NOT NULL,
        hardware_interface_ref UUID REFERENCES engineering_hardware_interfaces(id) ON DELETE CASCADE,
        network_ref TEXT,
        status TEXT NOT NULL DEFAULT 'ASSIGNED' CHECK (status IN ('PROPOSED','ASSIGNED','CONFLICT','OUTDATED','INVALID')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE(project_id, technology, technology_address, hardware_interface_ref, network_ref)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_technology_address_binding_logical ON engineering_technology_address_bindings(project_id, logical_node_address)",
    """
    CREATE TABLE IF NOT EXISTS engineering_address_audit (
        event_id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES engineering_workflow_projects(project_id) ON DELETE CASCADE,
        hardware_node_id UUID REFERENCES engineering_hardware_nodes(id) ON DELETE SET NULL,
        event_type TEXT NOT NULL,
        actor TEXT,
        before_state JSONB,
        after_state JSONB,
        details JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_address_audit_project ON engineering_address_audit(project_id, event_id DESC)",
    """
    CREATE TABLE IF NOT EXISTS engineering_communication_resources (
        project_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('CommunicationCapability','CommunicationController','PhysicalPort','NetworkConnection')),
        resource_id TEXT NOT NULL,
        body JSONB NOT NULL,
        version INTEGER NOT NULL DEFAULT 1,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id, kind, resource_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_execution_goals (
        project_id TEXT NOT NULL,
        workload_id TEXT NOT NULL,
        body JSONB NOT NULL,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id, workload_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS engineering_safety_requirements (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        project_id TEXT NOT NULL DEFAULT 'default',
        name TEXT NOT NULL,
        description TEXT,
        domain TEXT,
        function_id UUID NOT NULL REFERENCES engineering_functions(id) ON DELETE RESTRICT,
        configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
        version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
        lifecycle_state TEXT NOT NULL DEFAULT 'draft'
            CHECK (lifecycle_state IN ('draft', 'active', 'deprecated', 'superseded')),
        source TEXT NOT NULL DEFAULT 'manual'
            CHECK (source IN ('manual', 'import', 'ai_generated', 'simulation_derived')),
        provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
        confidence DOUBLE PRECISION CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        review_state TEXT NOT NULL DEFAULT 'unreviewed'
            CHECK (review_state IN ('unreviewed', 'in_review', 'reviewed', 'rejected')),
        approval_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (approval_state IN ('pending', 'approved', 'rejected')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        created_by TEXT,
        modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        modified_by TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_safety_requirements_project ON engineering_safety_requirements(project_id)",
)


KNOWLEDGE_MIGRATION = (
    "CREATE EXTENSION IF NOT EXISTS vector",
    """CREATE TABLE IF NOT EXISTS engineering_knowledge_epochs (
        project_id TEXT PRIMARY KEY, revision BIGINT NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS engineering_knowledge_generations (
        project_id TEXT NOT NULL, space TEXT NOT NULL, revision BIGINT NOT NULL,
        manifest JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        PRIMARY KEY(project_id,space))""",
    """CREATE TABLE IF NOT EXISTS engineering_knowledge_vectors (
        project_id TEXT NOT NULL, space TEXT NOT NULL, embedding_id TEXT NOT NULL,
        embedding vector NOT NULL, text TEXT NOT NULL, metadata JSONB NOT NULL,
        search_text TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple',text)) STORED,
        PRIMARY KEY(project_id,space,embedding_id))""",
    # The canonical Python tokenizer transliterates/decomposes engineering
    # terms. Index its derived text, while preserving literal source text.
    "ALTER TABLE engineering_knowledge_vectors ADD COLUMN IF NOT EXISTS lexical_text TEXT",
    "DROP INDEX IF EXISTS idx_knowledge_text",
    "ALTER TABLE engineering_knowledge_vectors DROP COLUMN IF EXISTS search_text",
    "ALTER TABLE engineering_knowledge_vectors ADD COLUMN search_text TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple',COALESCE(lexical_text,text))) STORED",
    "CREATE INDEX IF NOT EXISTS idx_knowledge_text ON engineering_knowledge_vectors USING GIN(search_text)",
    "CREATE INDEX IF NOT EXISTS idx_knowledge_metadata ON engineering_knowledge_vectors USING GIN(metadata)",
    "CREATE INDEX IF NOT EXISTS idx_knowledge_object_scope ON engineering_knowledge_vectors(project_id,space,(metadata->>'object_id'))",
    "CREATE INDEX IF NOT EXISTS idx_knowledge_source_review ON engineering_optimization_proposals(project_id,category,status)",
    """CREATE OR REPLACE FUNCTION engineering_invalidate_knowledge() RETURNS trigger
        LANGUAGE plpgsql AS $$ DECLARE scope TEXT; BEGIN
        FOR scope IN SELECT DISTINCT value FROM unnest(ARRAY[
            CASE WHEN TG_OP<>'INSERT' THEN OLD.project_id END,
            CASE WHEN TG_OP<>'DELETE' THEN NEW.project_id END]) value
            WHERE value IS NOT NULL ORDER BY value LOOP
            PERFORM pg_advisory_xact_lock(hashtextextended('engineering-project:' || scope,0));
        END LOOP;
        IF TG_TABLE_NAME='engineering_deleted_projects' AND TG_OP='INSERT' THEN
            DELETE FROM engineering_knowledge_vectors WHERE project_id=NEW.project_id;
            DELETE FROM engineering_knowledge_generations WHERE project_id=NEW.project_id;
        ELSIF TG_TABLE_NAME<>'engineering_deleted_projects' THEN
            IF TG_OP='DELETE' THEN
                DELETE FROM engineering_knowledge_vectors WHERE project_id=OLD.project_id
                    AND (metadata->>'object_id'=COALESCE(to_jsonb(OLD)->>'id',to_jsonb(OLD)->>'proposal_id')
                         OR metadata->>'proposal_id'=to_jsonb(OLD)->>'proposal_id');
            ELSIF TG_OP='UPDATE' AND (
                to_jsonb(NEW)->>'lifecycle_state' IN ('deprecated','superseded') OR
                to_jsonb(NEW)->>'review_state'='rejected' OR to_jsonb(NEW)->>'approval_state'='rejected' OR
                to_jsonb(NEW)->>'status' IN ('REJECTED','SUPERSEDED')) THEN
                DELETE FROM engineering_knowledge_vectors WHERE project_id=OLD.project_id
                    AND (metadata->>'object_id'=COALESCE(to_jsonb(OLD)->>'id',to_jsonb(OLD)->>'proposal_id')
                         OR metadata->>'proposal_id'=to_jsonb(OLD)->>'proposal_id');
            END IF;
        END IF;
        IF TG_OP <> 'INSERT' THEN
            INSERT INTO engineering_knowledge_epochs(project_id,revision) VALUES(OLD.project_id,1)
            ON CONFLICT(project_id) DO UPDATE SET revision=engineering_knowledge_epochs.revision+1;
        END IF;
        IF TG_OP <> 'DELETE' AND (TG_OP='INSERT' OR NEW.project_id IS DISTINCT FROM OLD.project_id) THEN
            INSERT INTO engineering_knowledge_epochs(project_id,revision) VALUES(NEW.project_id,1)
            ON CONFLICT(project_id) DO UPDATE SET revision=engineering_knowledge_epochs.revision+1;
        END IF;
        RETURN NULL;
        END $$""",
    """CREATE OR REPLACE FUNCTION engineering_invalidate_review_knowledge() RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE old_row jsonb; new_row jsonb; old_value jsonb; new_value jsonb; scope text;
        BEGIN
        old_row := CASE WHEN TG_OP='INSERT' THEN NULL ELSE to_jsonb(OLD) END;
        new_row := CASE WHEN TG_OP='DELETE' THEN NULL ELSE to_jsonb(NEW) END;
        IF TG_TABLE_NAME='engineering_agent_conversations' THEN
            old_value := CASE WHEN old_row IS NULL OR old_row #> '{state,engineering_draft}' IS NULL THEN NULL ELSE jsonb_build_array(old_row #> '{state,engineering_draft,project_id}', old_row #> '{state,engineering_draft,sources}') END;
            new_value := CASE WHEN new_row IS NULL OR new_row #> '{state,engineering_draft}' IS NULL THEN NULL ELSE jsonb_build_array(new_row #> '{state,engineering_draft,project_id}', new_row #> '{state,engineering_draft,sources}') END;
        ELSIF TG_TABLE_NAME='engineering_workflow_projects' THEN
            old_value := CASE WHEN old_row IS NULL THEN NULL ELSE jsonb_build_array(old_row #> '{context,results_human_review_v1}', old_row -> 'versions') END;
            new_value := CASE WHEN new_row IS NULL THEN NULL ELSE jsonb_build_array(new_row #> '{context,results_human_review_v1}', new_row -> 'versions') END;
        ELSIF TG_TABLE_NAME='engineering_simulation_snapshots' THEN
            old_value := CASE WHEN old_row IS NULL THEN NULL ELSE jsonb_build_array(old_row -> 'id', old_row -> 'status', old_row -> 'job_id', old_row -> 'is_outdated', old_row -> 'source_versions', old_row -> 'validation_snapshot_id') END;
            new_value := CASE WHEN new_row IS NULL THEN NULL ELSE jsonb_build_array(new_row -> 'id', new_row -> 'status', new_row -> 'job_id', new_row -> 'is_outdated', new_row -> 'source_versions', new_row -> 'validation_snapshot_id') END;
        ELSE
            old_value := CASE WHEN old_row IS NULL THEN NULL ELSE jsonb_build_array(old_row -> 'id', old_row -> 'analysis_type', old_row -> 'status', old_row -> 'is_outdated', old_row -> 'source_versions', old_row -> 'input_data', old_row -> 'findings') END;
            new_value := CASE WHEN new_row IS NULL THEN NULL ELSE jsonb_build_array(new_row -> 'id', new_row -> 'analysis_type', new_row -> 'status', new_row -> 'is_outdated', new_row -> 'source_versions', new_row -> 'input_data', new_row -> 'findings') END;
        END IF;
        IF old_value IS DISTINCT FROM new_value OR old_row ->> 'project_id' IS DISTINCT FROM new_row ->> 'project_id' THEN
            FOR scope IN SELECT DISTINCT value FROM unnest(ARRAY[old_row ->> 'project_id',new_row ->> 'project_id']) value WHERE value IS NOT NULL ORDER BY value LOOP
                PERFORM pg_advisory_xact_lock(hashtextextended('engineering-project:' || scope,0));
                INSERT INTO engineering_knowledge_epochs(project_id,revision) VALUES(scope,1)
                ON CONFLICT(project_id) DO UPDATE SET revision=engineering_knowledge_epochs.revision+1;
            END LOOP;
        END IF;
        RETURN NULL;
        END $$""",
    *(f"""DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_trigger
        WHERE tgrelid='{table}'::regclass AND tgname='knowledge_review_changed') THEN
        CREATE TRIGGER knowledge_review_changed AFTER INSERT OR UPDATE OR DELETE ON {table}
        FOR EACH ROW EXECUTE FUNCTION engineering_invalidate_review_knowledge(); END IF; END $$"""
      for table in ('engineering_workflow_projects','engineering_agent_conversations','engineering_simulation_snapshots','engineering_analysis_snapshots')),
    *(f"""DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_trigger
        WHERE tgrelid='{table}'::regclass AND tgname='knowledge_source_changed') THEN
        CREATE TRIGGER knowledge_source_changed AFTER INSERT OR UPDATE OR DELETE ON {table}
        FOR EACH ROW EXECUTE FUNCTION engineering_invalidate_knowledge(); END IF; END $$"""
      for table in ("engineering_hardware_nodes", "engineering_functions", "engineering_interfaces",
                    "engineering_messages", "engineering_signals", "engineering_relations",
                    "engineering_routing_entries", "engineering_deleted_projects", "engineering_optimization_proposals")),
)


def ensure_schema(connection, statements: Iterable[str] = MIGRATION_STATEMENTS) -> None:
    """Apply the current schema exactly once per database version."""
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
        connection.execute(MIGRATION_STATEMENTS[0])
        applied = connection.execute(
            "SELECT 1 FROM engineering_schema_migrations WHERE version = %s",
            (SCHEMA_VERSION,),
        ).fetchone()
        if applied:
            return
        for statement in tuple(statements)[1:]:
            connection.execute(statement)
        for statement in KNOWLEDGE_MIGRATION:
            connection.execute(statement)
        connection.execute(
            "INSERT INTO engineering_schema_migrations (version) VALUES (%s)",
            (SCHEMA_VERSION,),
        )


def schema_status(connection) -> dict[str, int | bool]:
    row = connection.execute(
        "SELECT COALESCE(MAX(version), 0) AS version FROM engineering_schema_migrations"
    ).fetchone()
    version = int(row["version"] if isinstance(row, dict) else row[0])
    return {"ready": version >= SCHEMA_VERSION, "version": version, "expected_version": SCHEMA_VERSION}
