import { stateSignature } from './wizard-intake-client.ts';
import { DOCUMENT_EQUIPMENT_MARKER } from './document-clarification.ts';

/** A signature binds literal source separately from trusted reviewed metadata. */
export type ReferenceSignatureInput = {
  project: string; mode: string; originalSource: string; equipment: unknown | null; parts: readonly unknown[];
};
const VERSION = 'nis-reference-signature-v2';
export function referenceInputSignature(input: ReferenceSignatureInput): string {
  return stateSignature([VERSION, input.project, input.mode, input.originalSource, input.equipment, input.parts]);
}

/** JSON.parse accepts repeated keys; reject them in legacy metadata, whose
 * legitimate source is JSON.stringify of a single reviewed object. */
function parseLegacyMetadata(raw: string): unknown {
  const value: unknown = JSON.parse(raw);
  // JSON.stringify cannot emit non-finite numbers. Do not let 1e400 alias
  // a legitimate null through JSON.stringify during semantic comparison.
  const finite = (item: unknown): boolean => {
    if (typeof item === 'number') return Number.isFinite(item);
    if (Array.isArray(item)) return item.every(finite);
    if (item && typeof item === 'object') return Object.values(item).every(finite);
    return true;
  };
  if (!finite(value)) throw new Error('non-finite JSON number');
  let pos = 0;
  const whitespace = () => { while (/\s/.test(raw[pos] ?? '') && pos < raw.length) pos++; };
  const string = () => {
    const start = pos++; let escaped = false;
    while (pos < raw.length) {
      const ch = raw[pos++];
      if (escaped) escaped = false;
      else if (ch === '\\') escaped = true;
      else if (ch === '"') return JSON.parse(raw.slice(start, pos)) as string;
    }
    throw new Error('invalid JSON string');
  };
  const scan = (): void => {
    whitespace(); const ch = raw[pos];
    if (ch === '{') {
      pos++; whitespace(); const seen = new Set<string>();
      if (raw[pos] === '}') { pos++; return; }
      for (;;) {
        whitespace(); if (raw[pos] !== '"') throw new Error('invalid key');
        const key = string(); if (seen.has(key)) throw new Error('duplicate key'); seen.add(key);
        whitespace(); if (raw[pos++] !== ':') throw new Error('invalid separator');
        scan(); whitespace(); const next = raw[pos++]; if (next === '}') return;
        if (next !== ',') throw new Error('invalid object');
      }
    }
    if (ch === '[') {
      pos++; whitespace(); if (raw[pos] === ']') { pos++; return; }
      for (;;) { scan(); whitespace(); const next = raw[pos++]; if (next === ']') return; if (next !== ',') throw new Error('invalid array'); }
    }
    if (ch === '"') { string(); return; }
    const m = /^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/.exec(raw.slice(pos));
    if (!m) throw new Error('invalid literal'); pos += m[0].length;
  };
  scan(); whitespace(); if (pos !== raw.length) throw new Error('invalid trailing text');
  return value;
}

/** Legacy signatures never carried project/mode: callers must supply their
 * server-owned stored draft binding; never derive this from model output. */
export function referenceSignatureMatches(stored: string, input: ReferenceSignatureInput,
  binding: {project: string; mode: string}): boolean {
  if (binding.project !== input.project || binding.mode !== input.mode || !stored) return false;
  if (stored === referenceInputSignature(input)) return true;
  try {
    const legacy: unknown = parseLegacyMetadata(stored);
    if (!Array.isArray(legacy)) return false;
    if (legacy[0] === VERSION && legacy.length === 6) {
      return legacy[1] === input.project && legacy[2] === input.mode
        && legacy[3] === input.originalSource && stateSignature(legacy[4]) === stateSignature(input.equipment)
        && stateSignature(legacy[5]) === stateSignature(input.parts);
    }
    if (legacy.length !== 10 || typeof legacy[0] !== 'string' || input.parts.length !== 9) return false;
    if (stateSignature(legacy.slice(1)) !== stateSignature(input.parts)) return false;
    if (input.equipment === null) return legacy[0] === input.originalSource;
    const prefix = `${input.originalSource}\n${DOCUMENT_EQUIPMENT_MARKER}`;
    if (!legacy[0].startsWith(prefix)) return false;
    const value = parseLegacyMetadata(legacy[0].slice(prefix.length));
    return value !== null && typeof value === 'object' && !Array.isArray(value)
      && stateSignature(value) === stateSignature(input.equipment);
  } catch { return false; }
}

/** Hydration is not a user edit. Never consume its saved failure before the
 * server draft and all corresponding UI fields have completed restoration. */
export function referenceFailureForHydratedInput(ready: boolean,
  saved: {referenceSignature: string; referenceError: string; project: string; mode: string} | null,
  input: ReferenceSignatureInput): {consume: boolean; error: string} {
  if (!ready) return {consume: false, error: ''};
  if (!saved) return {consume: false, error: ''};
  return referenceSignatureMatches(saved.referenceSignature, input, saved)
    ? {consume: true, error: saved.referenceError} : {consume: false, error: ''};
}

/** Legacy records lack the UI binding; never overwrite a binding already saved. */
export function restoreReferenceDesignMode<T extends {mode?: string}>(stored: T | null, mode: string): (T & {mode: string}) | null {
  return stored ? { ...stored, mode: stored.mode ?? mode } : null;
}

/** Invalidate only a restored reference failure when a new reference action starts. */
export function invalidateRestoredReferenceFailure(saved: {referenceSignature: string; referenceError: string} | null): void {
  if (saved) { saved.referenceSignature = ''; saved.referenceError = ''; }
}
