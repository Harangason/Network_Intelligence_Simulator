import { readIntakeDraft, saveIntakeDraft } from './project-intake.ts';

export type WizardResume = { phase: 'intake' | 'execution'; mode: 'full' | 'can'; step?: number; status: string };
type StoredDraft<T> = { schema_version: number; project_id: string; mode: string; revision: number;
  operation_id: string; state: T; status: string; base_request_revision?: string | null };
const browserProject = /^\d{17}-[a-z0-9]{8}$/i;
const sameProject = (a: string, b: string) => a === b || (browserProject.test(a) && `network-project-${a}` === b)
  || (browserProject.test(b) && `network-project-${b}` === a);
export function stateSignature(value: unknown) {
  return JSON.stringify(value, (_key, item) => item && typeof item === 'object' && !Array.isArray(item)
    ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item);
}

export function wizardProjectDestination(projectId: string, resume?: WizardResume | null) {
  const query = new URLSearchParams({ project: projectId });
  if (resume) {
    query.set('assistant', 'project');
    if (resume.mode === 'can') query.set('wizard_mode', 'can');
  }
  return `/studio/engineering?${query}`;
}

/** One editor's CAS/operation queue. The server remains authoritative across tabs. */
export class WizardIntakeStore<T> {
  private revision = 0;
  private initialized = false;
  private acknowledged = '';
  private queue: Promise<unknown> = Promise.resolve();
  private pending: { operation_id: string; revision: number; state: T; signature: string; request_revision: string | null } | null = null;
  private conflict: Error | null = null;
  private csrf = '';
  private baseRequestRevision: string | null = null;
  private storedStatus = '';
  private reading: Promise<T | null> | null = null;
  recovery: T | null = null;
  private project: string;
  private mode: 'full' | 'can';
  private localRecovery: boolean;
  constructor(project: string, mode: 'full' | 'can', localRecovery = true) {
    this.project = project; this.mode = mode; this.localRecovery = localRecovery;
  }

  private async remote() {
    const response = await fetch(`/api/engineering/agent/wizard-intake?mode=${this.mode}`, {
      headers: { 'X-Project-ID': this.project }, cache: 'no-store', signal: AbortSignal.timeout(15000),
    });
    return this.result(response);
  }

  private async result(response: Response): Promise<StoredDraft<T> | null> {
    const result = await response.json();
    if (!response.ok || !result.success) {
      const error = new Error(result.error ?? result.findings?.[0]?.message ?? 'Wizardentwurf konnte nicht gespeichert oder geladen werden.');
      if (result.status === 'CONFLICT') this.conflict = error;
      throw error;
    }
    const draft = result.data as StoredDraft<T> | null;
    if (draft && (draft.schema_version !== 1 || !sameProject(draft.project_id, this.project)
      || draft.mode !== this.mode || !Number.isInteger(draft.revision) || draft.revision < 1))
      throw new Error('Der gespeicherte Wizardentwurf passt nicht zu diesem Projekt oder Modus.');
    return draft;
  }

  read(): Promise<T | null> {
    return this.reading ??= this.load().finally(() => { this.reading = null; });
  }

  private async load(): Promise<T | null> {
    await this.queue.catch(() => undefined);
    const draft = await this.remote(); // Unavailable never means an empty project.
    this.revision = draft?.revision ?? 0;
    this.initialized = true;
    this.conflict = null; this.pending = null;
    this.acknowledged = draft ? stateSignature(draft.state) : '';
    this.baseRequestRevision = draft?.base_request_revision ?? null;
    this.storedStatus = draft?.status ?? '';
    const recovery = this.localRecovery ? await readIntakeDraft<T>(this.project, this.mode).catch(() => null) : null;
    this.recovery = draft && recovery && stateSignature(recovery) !== this.acknowledged ? recovery : null;
    if (draft?.status === 'NEW' && recovery) {
      await this.save(recovery); this.recovery = null;
      return recovery;
    }
    if (draft) return draft.status === 'NEW' ? null : draft.state;
    if (recovery) await this.save(recovery); // One guarded migration; never overwrite a server draft.
    return recovery;
  }

  bindRequest(revision: string | undefined) { this.baseRequestRevision = revision ?? null; }
  editableFor(revision: string | undefined) {
    return this.storedStatus === 'EDITING' && Boolean(revision) && revision === this.baseRequestRevision;
  }

  save(state: T): Promise<void> {
    const next = this.queue.catch(() => undefined).then(() => this.write(state));
    this.queue = next;
    return next;
  }

  private async write(state: T) {
    const signature = stateSignature(state);
    if (!this.pending && signature === this.acknowledged) return;
    if (this.localRecovery) await saveIntakeDraft(this.project, this.mode, state).catch(() => undefined);
    if (!this.initialized) throw new Error('Der Projektentwurf wurde noch nicht erfolgreich geladen.');
    if (this.conflict) throw this.conflict;
    // Resolve an uncertain preceding write with its original operation before
    // sending newer edits. A conflict blocks writes until deliberate reload.
    if (this.pending) await this.sendPending();
    if (signature === this.acknowledged) return;
    this.pending = { operation_id: crypto.randomUUID(), revision: this.revision, state, signature,
      request_revision: this.baseRequestRevision };
    await this.sendPending();
  }

  private async sendPending() {
    const pending = this.pending!;
    const body = JSON.stringify({ mode: this.mode, operation_id: pending.operation_id, revision: pending.revision,
      state: pending.state, request_revision: pending.request_revision });
    try {
      const send = async () => {
        if (!this.csrf) {
          const session = await fetch('/api/engineering/agent/review-session', {
            headers: { 'X-Project-ID': this.project }, cache: 'no-store', signal: AbortSignal.timeout(15000),
          });
          const value = await session.json();
          if (!session.ok || typeof value.csrf_token !== 'string' || !value.csrf_token)
            throw new Error('Die Projektsitzung ist nicht verfügbar.');
          this.csrf = value.csrf_token;
        }
        return fetch('/api/engineering/agent/wizard-intake', {
          method: 'PUT', headers: { 'Content-Type': 'application/json', 'X-Project-ID': this.project,
            'X-Review-CSRF': this.csrf, 'X-Human-Review': 'confirmed' },
          body, signal: AbortSignal.timeout(15000),
        });
      };
      let response = await send();
      if (response.status === 403) {
        this.csrf = '';
        response = await send();
      }
      if (response.status === 403) this.csrf = '';
      const accepted = await this.result(response);
      if (!accepted || accepted.operation_id !== pending.operation_id) throw new Error('Die Speicherung wurde nicht bestätigt.');
      this.revision = accepted.revision;
      this.acknowledged = pending.signature;
      this.pending = null;
    } catch (error) {
      // A response can be lost after commit. Only its matching stored operation
      // acknowledges this write; a different tab's state is never adopted silently.
      const current = await this.remote().catch(() => null);
      if (current?.operation_id === pending.operation_id) {
        this.revision = current.revision; this.acknowledged = pending.signature; this.pending = null;
        return;
      }
      throw error;
    }
  }
}
