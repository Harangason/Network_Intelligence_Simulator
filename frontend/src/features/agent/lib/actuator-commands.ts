import type { ExtractedEngineeringChain } from './engineering-specification.ts';

export const ACTUATOR_COMMANDS = {
  ON_OFF: { length_bits: 1, data_type: 'unsigned', unit: 'code', factor: 1,
    min_value: 0, max_value: 1, semantic: { semantic_type: 'BOOLEAN', meaning: 'Angeforderter Schaltzustand' },
    data: { enum_values: { OFF: 0, ON: 1 }, default_value: 'OFF' } },
  OPEN_CLOSE: { length_bits: 1, data_type: 'unsigned', unit: 'code', factor: 1,
    min_value: 0, max_value: 1, semantic: { semantic_type: 'BOOLEAN', meaning: 'Ventil öffnen oder schließen' },
    data: { enum_values: { CLOSE: 0, OPEN: 1 }, default_value: 'CLOSE' } },
  POSITION: { length_bits: 10, data_type: 'unsigned', unit: '%', factor: 0.1,
    min_value: 0, max_value: 100, semantic: { semantic_type: 'NUMERIC', meaning: 'Angeforderte Stellposition' },
    data: { minimum: 0, maximum: 100, resolution: 0.1 } },
} as const;

export function actuatorCommands(text: string): Record<string, unknown> {
  const raw = text.match(/^- (?:Weitere Hinweise:\s*-\s*)?Aktor-Befehle:\s*(\{[^\r\n]*\})\s*$/m)?.[1];
  try {
    const value: unknown = JSON.parse(raw ?? '{}');
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
  } catch { return {}; }
}

export function actuatorCommandChoice(command: unknown): string {
  if (!command || typeof command !== 'object' || Array.isArray(command)) return '';
  // Preserve custom encodings; only our exact selections are shown as presets.
  return Object.entries(ACTUATOR_COMMANDS).find(([, value]) => JSON.stringify(command) === JSON.stringify(value))?.[0] ?? 'CUSTOM';
}

export function resolvedActuatorCommands(chains: ExtractedEngineeringChain[], text: string): Record<string, unknown> {
  const commands = actuatorCommands(text);
  // An imported, already confirmed wizard contract keeps its historical
  // encoding. New defaults must never rewrite that contract on re-execution.
  if (/per Wizard-Uebernehmen bestaetigt/.test(text) && !/^- Generierungsmodus:\s*EXAMPLE_PROJECT\s*$/m.test(text)) return commands;
  for (const chain of chains) {
    if (chain.device_type !== 'ActuatorController' || commands[chain.hardware_name]
        || !/(?:Schaltausgang|SchaltausgangActuator|Stellglied|StellgliedActuator)$/.test(chain.hardware_name)) continue;
    const proposal = proposedActuatorCommand(chain.hardware_name);
    if (proposal) commands[chain.hardware_name] = ACTUATOR_COMMANDS[proposal.choice];
  }
  return commands;
}

export function actuatorCommandLabel(role: string, name: string, purpose = ''): string {
  if (role !== 'ACTUATOR') return '';
  return /ventil|valve/i.test(`${name} ${purpose}`) ? 'Ventilbefehl' : 'Aktorbefehl';
}

export function proposedActuatorCommand(name: string, purpose = ''): { choice: keyof typeof ACTUATOR_COMMANDS; reason: string } | null {
  // A drive name does not define its commanded physical quantity. Keep torque
  // and speed requirements available for a reviewed custom wire definition.
  if (/drehmoment|torque|drehzahl|rotational[ -]?speed|\brpm\b/i.test(purpose)) return null;
  if (/ventil|valve/i.test(name) && /\bproportional\w*\b/i.test(purpose))
    return { choice: 'POSITION', reason: 'Proportionales Ventil: Stellposition als editierbare Entwurfsvorgabe' };
  if (/(?:Schaltausgang|SchaltausgangActuator)$/.test(name))
    return { choice: 'ON_OFF', reason: 'Schaltausgang: Ein/Aus als editierbare Entwurfsvorgabe; Wirkung und Kodierung prüfen' };
  if (/(?:Stellglied|StellgliedActuator)$/.test(name))
    return { choice: 'POSITION', reason: 'Stellglied: 0–100 %, Auflösung 0,1 % als editierbare Entwurfsvorgabe' };
  if (/ventil|valve/i.test(name))
    return { choice: 'OPEN_CLOSE', reason: 'Öffnendes oder schließendes Stellglied; binären Entwurf und Kodierung prüfen' };
  if (/relais|relay|schalt/i.test(name))
    return { choice: 'ON_OFF', reason: 'Schaltendes Stellglied; neutralen Ein/Aus-Entwurf und Kodierung prüfen' };
  const meaning = `${name} ${purpose}`;
  const relativePosition = /0\s*(?:[-–—]|\.\.|bis|to)\s*100\s*%|(?:relative\w*\s+(?:stell)?position)|(?:stell)?position\s+(?:in\s+)?(?:prozent|percent)/i;
  if (/(?:stell)?position/i.test(meaning) && relativePosition.test(meaning))
    return { choice: 'POSITION', reason: 'Relative Stellposition: 0–100-%-Entwurf, Bereich und Auflösung prüfen' };
  return null;
}

export function unresolvedActuatorCommands(chains: ExtractedEngineeringChain[], text: string): string[] {
  const commands = actuatorCommands(text);
  return [...new Set(chains.filter(chain => chain.device_type === 'ActuatorController'
    && !actuatorCommandChoice(commands[chain.hardware_name])
    && !(chain.configuration?.actuator_command_template as { source?: string } | undefined)?.source?.startsWith('wizard-')
    && !/(?:Schaltausgang|SchaltausgangActuator|Stellglied|StellgliedActuator)$/.test(chain.hardware_name))
    .map(chain => chain.hardware_name))];
}

export function selectActuatorCommand(text: string, name: string, choice: string, source = text): string {
  if (!(choice in ACTUATOR_COMMANDS)) return text;
  const commands = actuatorCommands(source);
  commands[name] = ACTUATOR_COMMANDS[choice as keyof typeof ACTUATOR_COMMANDS];
  return `${text.replace(/\n?^- (?:Weitere Hinweise:\s*-\s*)?Aktor-Befehle:[^\r\n]*$/gm, '').trim()}\n- Aktor-Befehle: ${JSON.stringify(commands)}`;
}
