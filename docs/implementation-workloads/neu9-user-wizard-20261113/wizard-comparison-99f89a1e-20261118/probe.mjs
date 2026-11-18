import fs from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import { createHash } from 'node:crypto';

const out = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(out, '../../../..');
const sourcePath = path.join(root, 'docs/implementation-workloads/document-function-owner-cross-reference-20261017/reference-source-review/neu 9.txt');
const bytes = await fs.readFile(sourcePath);
const source = bytes.toString('utf8');
const decisions = '\nVerbindliche Nutzerklärung: 25 LIN-Netze aus dem Systemumfang, 10 CAN-FD-Netze und 5 Automotive-Ethernet-Netze.';
const result = { scope: 'Offline pure parser/cluster comparison; no model call, browser, API write, database, or simulation.',
  source_path: sourcePath, source_sha256: createHash('sha256').update(bytes).digest('hex'), cases: [] };
const targets = { ecus: 50, sensors: 100, actuators: 100, gateways: 1 };
for (const [version, base, options] of [
  ['nov02-normal-wizard', path.join(out, 'nov02'), {}],
  ['head-nov10-preview', path.join(out, 'head'), { preview: true }],
  ['current-source-preview', root, { preview: true, sourceOnly: true }],
  ['current-legacy-parser-control', root, {}],
]) {
  const load = relative => import(pathToFileURL(path.join(base, 'frontend/src', relative)).href);
  const specLib = await load('features/agent/lib/engineering-specification.ts');
  const clusterLib = await load('features/agent/lib/equipment-clustering.ts');
  const documentLib = await load('features/agent/lib/document-clarification.ts');
  for (const stage of ['raw-source', 'reviewed-aggregate-facts']) {
    let input = source + decisions;
    if (stage === 'reviewed-aggregate-facts') {
      // Controlled fixture matching the four observed aggregate source statements.
      // This isolates handoff semantics; it is not a new native extraction result.
      const components = [
        ['**100 Sensoren**', 'SENSOR', 100], ['**100 Aktuatoren**', 'ACTUATOR', 100],
        ['**50 Funktions-ECUs**', 'CONTROLLER', 50], ['**1 zentrales Gateway**', 'GATEWAY', 1],
      ].map(([name, role, quantity]) => ({ name, role, quantity, kind: 'INSTANCE', source_quote: '- ' + name, source_context: ['1. Systemumfang'] }));
      const proposal = { source_name: 'neu 9.txt', source_sha256: result.source_sha256, source_chars: source.length,
        interpretation: { components, technologies: [] } };
      input += '\n- Dokument-Geräte: ' + JSON.stringify(documentLib.reviewDocumentEquipment(source, proposal, {}, false));
    }
    const spec = specLib.extractEngineeringSpecification(input, targets, 'automotive', false, options);
    const clusters = clusterLib.buildEquipmentClusters(spec.chains, [
      { id: 'lin', label: 'LIN', count: 25 }, { id: 'can_fd', label: 'CAN-FD', count: 10 }, { id: 'ethernet', label: 'Ethernet', count: 5 },
    ], 'automotive');
    const devices = [...new Map(spec.chains.map(c => [c.hardware_name, c])).values()];
    const counts = Object.fromEntries(['Gateway','ECU','SensorController','ActuatorController'].map(type => [type,
      devices.filter(c => type === 'ECU' ? specLib.isEngineeringControllerDevice(c.device_type) : c.device_type === type).length]));
    result.cases.push({ version, stage, generation_mode_from_source_words: specLib.engineeringGenerationMode(input),
      target_counts: spec.targetCounts, device_counts: counts, unique_devices: devices.length, chain_rows: spec.chains.length,
      documentReviewRequired: !!spec.documentReviewRequired, sourcePlanningRequired: !!spec.sourcePlanningRequired,
      cluster_count: clusters.length, assigned_sensors: clusters.flatMap(c=>c.controllers).reduce((n,c)=>n+c.sensors.length,0),
      assigned_actuators: clusters.flatMap(c=>c.controllers).reduce((n,c)=>n+c.actuators.length,0),
      unassigned: clusters.reduce((n,c)=>n+c.unassigned.length,0),
      cluster_details: clusters.map(c=>({id:c.id,label:c.label,devices:c.devices.length,controllers:c.controllers.length,
        functions:c.controllers.reduce((n,b)=>n+(b.functions?.length??0),0),unassigned:c.unassigned.length})),
      device_details: devices.map(c=>({name:c.hardware_name,type:c.device_type,signal:c.signal_name,
        owner:c.configuration?.functional_owner,evidence:c.configuration?.design_evidence,connection:c.interface_type})) });
  }
}
await fs.writeFile(path.join(out,'probe-result.json'), JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result.cases.map(({device_details,cluster_details,...c})=>({...c,labels:cluster_details.map(d=>d.label)})),null,2));
