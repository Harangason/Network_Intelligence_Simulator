"use client";

import { readActiveProjectId } from '@/features/settings/lib/user-settings';
import { requestReviewSession, fetchReviewMutation, createReviewLeaseSlot, createReviewBusySlot } from '@/features/agent/lib/review-session';

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { reconcileQuestionSelection } from '@/features/agent/lib/question-selection';
import type { EngineeringAgentEvent, EngineeringProposal } from "@/features/agent/lib/engineering-agent";
import { publishEngineeringModelChanged } from "@/features/engineering/lib/engineering-events";
import { notifyWorkflowChanged } from "../../workflow/ui/workflow-header";
import { WorkloadProgress } from "./workload-progress";
import { GoalHardwareFacts } from './goal-hardware-facts';
import { useGoalResponse } from '@/features/agent/lib/use-goal-response';
import { EngineeringOutputs } from '../../engineering/ui/engineering-outputs';
import { AssistantCapabilityCards } from './assistant-capability-cards';
import { ProjectDraftEditor } from '../../projects/ui/project-draft-editor';
import type { AgentInput, InteractiveQuestion } from "@/features/agent/lib/agent-response";
import { engineeringContextHref, readAssistantContext } from "@/features/agent/lib/assistant-context";
import { readConversation } from '@/features/agent/lib/conversation-client';
import { applyReviewedProposal, approveAndApplyWizardProposal, hasCompleteProposal, proposalChangePage, proposalFindingGroups, refreshProposal, restoreWizardProposal } from '@/features/agent/lib/proposal-client';

import { parameterReviewHref } from "@/features/communication/lib/technology-parameters";
import { agentValueLabel } from "./agent-tool-result";

function LazyDetails({ title, children }: { title: string; children: () => React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return <details onToggle={event => setOpen(event.currentTarget.open)}><summary>{title}</summary>{open && children()}</details>;
}

function FindingGroupDetails({ findings }: { findings: NonNullable<EngineeringProposal['validation_result']['findings']> }) {
  const [page, setPage] = useState(0);
  const size = 50;
  return <><nav aria-label="Befunde durchblättern">
    <button type="button" disabled={!page} onClick={() => setPage(page - 1)}>Zurück</button>
    <span>{page * size + 1}–{Math.min((page + 1) * size, findings.length)} von {findings.length}</span>
    <button type="button" disabled={(page + 1) * size >= findings.length} onClick={() => setPage(page + 1)}>Weiter</button>
  </nav><ul>{findings.slice(page * size, (page + 1) * size).map((finding, index) => <li key={index}>
    <strong>{finding.object_name}</strong>{finding.node_name && ` · ${finding.node_name}`}{finding.network_name && ` · ${finding.network_name}`}<p>{finding.code}: {finding.message}</p>
    {finding.missing_fields && <p>Fehlt: {finding.missing_fields.join(', ')}</p>}
  </li>)}</ul></>;
}

function ContextLinks({ refs, projectId }: { refs: Record<string, string>[]; projectId: string }) {
  const links = (items: Record<string, string>[]) => items.map((ref, i) => {
    const returnTo = typeof window !== 'undefined' ? `${window.location.pathname}${window.location.search}${window.location.hash}` : undefined;
    const href = engineeringContextHref(ref, projectId, returnTo);
    return href ? <a key={i} href={href}>{ref.name ?? ref.label ?? ref.object_type}{ref.id && !ref.name ? ` · ${ref.id.slice(0, 8)}` : ""}</a> : <span key={i}>{ref.name ?? ref.object_type}</span>;
  });
  return <nav className="engineering-context-links" aria-label="Betroffene Modellobjekte">{links(refs.slice(0, 3))}{refs.length > 3 && <LazyDetails title={`${refs.length - 3} weitere Objekte`}>{() => links(refs.slice(3))}</LazyDetails>}</nav>;
}

const statusLabels: Record<string, string> = {
  PROPOSED: "Vorschlag", VALIDATED: "Geprüft · Freigabe offen", APPROVED: "Freigegeben · Übernahme offen",
  APPLIED: "Übernommen", REJECTED: "Abgelehnt", OUTDATED: "Modellstand geändert · erneut prüfen",
};

function Value({ value, references = {}, label = "Angaben" }: { value: unknown; references?: Record<string, string>; label?: string }) {
  const [page, setPage] = useState(0);
  if (Array.isArray(value)) {
    if (!value.length) return <p>Keine Einträge.</p>;
    const size = 20;
    const currentPage = Math.min(page, Math.ceil(value.length / size) - 1);
    const first = currentPage * size;
    return <>{value.length > size && <nav aria-label={`${label} durchblättern`}>
      <button type="button" disabled={!currentPage} onClick={() => setPage(currentPage - 1)}>Zurück</button>
      <span>{first + 1}–{Math.min(first + size, value.length)} von {value.length}</span>
      <button type="button" disabled={first + size >= value.length} onClick={() => setPage(currentPage + 1)}>Weiter</button>
    </nav>}<ol start={first + 1}>{value.slice(first, first + size).map((item, index) => <li key={first + index}>
      <Value value={item} references={references} label={`${label}, Eintrag ${first + index + 1}`} />
    </li>)}</ol></>;
  }
  if (value && typeof value === "object") {
    const entries = Object.entries(value);
    if (!entries.length) return <p>Keine Angaben.</p>;
    const size = 20;
    const currentPage = Math.min(page, Math.ceil(entries.length / size) - 1);
    const first = currentPage * size;
    return <>{entries.length > size && <nav aria-label={`${label} durchblättern`}>
      <button type="button" disabled={!currentPage} onClick={() => setPage(currentPage - 1)}>Zurück</button>
      <span>{first + 1}–{Math.min(first + size, entries.length)} von {entries.length}</span>
      <button type="button" disabled={first + size >= entries.length} onClick={() => setPage(currentPage + 1)}>Weiter</button>
    </nav>}<dl>{entries.slice(first, first + size).map(([key, item]) => <div key={key}>
      <dt>{agentValueLabel(key)}</dt><dd><Value value={item} references={references} label={agentValueLabel(key)} /></dd>
    </div>)}</dl></>;
  }
  return <span>{value == null ? "Nicht angegeben" : typeof value === "boolean" ? (value ? "Ja" : "Nein") : (references[String(value)] ?? String(value))}</span>;
}

/** Use the existing field renderer, loading complete paginated data on demand. */
export function EngineeringValueDetails({ title, value, references = {} }: { title: string; value: unknown; references?: Record<string, string> }) {
  return <LazyDetails title={title}>{() => <Value value={value} references={references} label={title} />}</LazyDetails>;
}

function ProposalReview({ initial, projectId, wizardReview = false, onProposalChange, onReviewBusyChange }: { initial: EngineeringProposal; projectId: string; wizardReview?: boolean; onProposalChange?: (proposal: EngineeringProposal) => void; onReviewBusyChange?: (busy: boolean) => void }) {
  const [proposal, setProposal] = useState(initial);
  const reviewKey = JSON.stringify([projectId, initial.proposal_id, proposal.proposal_id, proposal.revision]);
  const reviewLife = useRef(createReviewLeaseSlot(reviewKey));
  const reviewBusyOwner = useRef(createReviewBusySlot());
  useLayoutEffect(() => {
    const dispose = reviewLife.current.mount(reviewKey);
    const mounted = reviewLife.current.capture();
    setBusy(false); setError('');
    return () => {
      if (reviewBusyOwner.current.release(mounted)) onReviewBusyChange?.(false);
      dispose();
    };
  }, [reviewKey]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState('');
  const [editing, setEditing] = useState(false);
  const [names, setNames] = useState<Record<string, string>>({});
  const [rationale, setRationale] = useState(initial.rationale);
  const [page, setPage] = useState(0);
  const base = `/api/engineering/agent/proposals/${encodeURIComponent(proposal.proposal_id)}`;
  useEffect(() => {
    if (busy) return;
    const controller = new AbortController();
    let refreshing = false;
    const refresh = () => {
      if (refreshing) return;
      refreshing = true;
      return (wizardReview && !loaded ? restoreWizardProposal(proposal, projectId, controller.signal)
        : refreshProposal(proposal, projectId, controller.signal, !loaded))
      .then(result => { if (!controller.signal.aborted) {
        if (!loaded || proposal.revision !== result.revision || proposal.proposal_id !== result.proposal_id) {
          setRationale(result.rationale); setNames({}); setEditing(false); setPage(0);
        }
        setProposal(result); onProposalChange?.(result); setLoaded(true); setLoadError('');
      } })
      .catch(cause => { if (!controller.signal.aborted) { setLoaded(false); setLoadError(cause instanceof Error ? cause.message : "Vorschlag konnte nicht vollständig geladen werden."); } })
      .finally(() => { refreshing = false; });
    };
    void refresh();
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void refresh(); }, 5000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [base, projectId, busy, proposal.revision, loaded, wizardReview]);
  async function action(kind: "approve" | "approveApply" | "reject" | "apply" | "validate" | "revise") {
    if (!loaded || !hasCompleteProposal(proposal) || busy) return;
    const lease = reviewLife.current.capture();
    const isCurrent = () => reviewLife.current.isCurrent(lease, reviewKey) && readActiveProjectId() === projectId;
    reviewBusyOwner.current.claim(lease);
    setBusy(true); onReviewBusyChange?.(true); setError("");
    try {
      const session = await requestReviewSession();
      if (!session.ok) throw new Error("Review-Sitzung konnte nicht geöffnet werden.");
      const { csrf_token } = await session.json();
      if (!isCurrent()) return;
      if (kind === "apply" || kind === "approveApply") {
        const persisted = kind === "approveApply"
          ? await approveAndApplyWizardProposal(proposal, projectId, csrf_token, isCurrent)
          : await applyReviewedProposal(proposal, projectId, csrf_token, isCurrent);
        if (!isCurrent()) return;
        setProposal(persisted);
        onProposalChange?.(persisted);
        setEditing(false);
        if (persisted.status === "APPLIED") {
          notifyWorkflowChanged();
          window.dispatchEvent(new Event("engineering:write-completed"));
          publishEngineeringModelChanged({ resource: "hardware-nodes", id: persisted.proposal_id, name: "Engineering-Vorschlag" });
        }
        return;
      }
      const actionPath = kind === "validate" || kind === "revise" ? kind : "review";
      const response = await fetchReviewMutation(`${base}/${actionPath}`, {
        method: "POST", headers: { "Content-Type": "application/json", "X-Project-ID": projectId,
          "X-Review-CSRF": csrf_token, "X-Human-Review": "confirmed" },
        body: JSON.stringify({ decision: kind, revision: proposal.revision, ...(kind === 'revise' ? { names, rationale } : {}) }),
      }, { isCurrent: isCurrent });
      const result = await response.json();
      if (!isCurrent()) return;
      if (!response.ok || !result.success) throw new Error(result.error ?? result.findings?.[0]?.message ?? "Aktion fehlgeschlagen.");
      const updated = { ...proposal, ...result.data };
      setProposal(updated); onProposalChange?.(updated);
      setEditing(false);
      if (result.data.status === "APPLIED") {
        notifyWorkflowChanged();
        window.dispatchEvent(new Event("engineering:write-completed"));
        publishEngineeringModelChanged({ resource: "hardware-nodes", id: proposal.proposal_id, name: "Engineering-Vorschlag" });
      }
    } catch (cause) { if (isCurrent()) setError(cause instanceof Error ? cause.message : "Aktion fehlgeschlagen."); }
    finally { if (isCurrent() && reviewBusyOwner.current.release(lease)) { setBusy(false); onReviewBusyChange?.(false); } }
  }
  const complete = loaded && hasCompleteProposal(proposal);
  const review = proposalChangePage(complete ? proposal : { ...proposal, changes: [] }, page);
  const references = Object.fromEntries((complete ? proposal.changes : []).map(change => [`$${change.local_ref}`, String(change.data?.name ?? change.object_name ?? change.object_type)]));
  return <section className="engineering-proposal-review" aria-label="Engineering-Vorschlag">
    <strong>{statusLabels[proposal.status]}</strong>
    {proposal.status === 'OUTDATED' && <p role="status">Gespeicherte Projektwerte haben sich seit der Prüfung geändert. „Erneut prüfen“ aktualisiert die Prüfung; danach kannst du die aktuelle Fassung freigeben und übernehmen.</p>}
    <p>{proposal.rationale}</p>
    <p>{proposal.change_count ?? proposal.changes.length} Änderungen</p>
    {complete && typeof proposal.validation_result.valid_count === 'number' && <p>
      {proposal.validation_result.requested ?? proposal.changes.length} geprüft · {proposal.validation_result.valid_count} gültig
      {' · '}{['APPROVED', 'APPLIED'].includes(proposal.status) ? 'freigegeben' : 'noch nicht freigegeben'}
      {' · '}{proposal.status === 'APPLIED' ? `${proposal.canonical_count ?? proposal.canonical_ids.length} übernommen` : 'noch nicht übernommen'}
    </p>}
    {!complete && <p role="status">Vorschlag wird mit den gespeicherten Projektwerten geladen und geprüft. Freigabe ist bis dahin gesperrt.</p>}
    {complete && Boolean(proposal.validation_result.findings?.length) && <section aria-label="Prüfbefunde des Vorschlags">
      <h4>{proposal.validation_result.findings!.length} Prüfbefunde</h4>
      {proposal.status === "APPLIED" && <p role="status">Befunde der Vorschlagsprüfung vor der Übernahme. Die Parameteransicht prüft den aktuellen Modellstand erneut.</p>}
      {proposalFindingGroups(proposal).map(group => <article key={group.key}>
        <strong>{['CAPACITY_UNVERIFIED','CAPACITY_DEVICE_EVIDENCE_MISSING'].includes(group.code) ? `${group.technology} · ${group.network} · ${group.findings.length} Anschlüsse ${group.code === 'CAPACITY_DEVICE_EVIDENCE_MISSING' ? 'mit offenem Gerätenachweis' : 'ohne Kapazitätsnachweis'}` : group.findings[0].object_name}</strong>
        <p>{group.findings[0].message}</p>
        {group.code === 'CAPACITY_UNVERIFIED' && (['i2c', 'spi'].includes(group.technology.toLowerCase())
          ? <><p>Busfrequenz und Gerätenachweis werden getrennt geprüft. Nach Übernahme des Modells die betroffenen Anschlüsse unter „Gerätespezifische Zeitdaten“ bearbeiten. Master, Adresse/Chip-Select, Transferumfang und Zeitgrenzen benötigen Geräteunterlagen; sie werden nicht aus Standardwerten erfunden.</p>
            <a className="button secondary tiny" href={`/studio/engineering?resource=hardware-interfaces&project=${encodeURIComponent(projectId)}`}>Geräteanschlüsse und Zeitdaten prüfen</a></>
          : <><p>Kapazitätsprüfung erfolgt mit dem Modell dieser Technologie nach Bestätigung und Übernahme der Parameter. Modellfreigabe bestätigt keine Kapazität.</p>
            <a className="button secondary tiny" href={parameterReviewHref(projectId, group.technology, proposal.proposal_id)}>Technologieparameter bearbeiten und bestätigen</a></>)}
        {group.code === 'CAPACITY_DEVICE_EVIDENCE_MISSING' && <><p>Hinweis · Blockiert die Simulation nicht. Gerätebelege bleiben für eine reale Implementierung offen.</p><a className="button secondary tiny" href={parameterReviewHref(projectId, group.technology, proposal.proposal_id)}>Gespeicherte Simulationsauslegung und Nachweise prüfen</a></>}
        {['CAPACITY_UNVERIFIED','CAPACITY_DEVICE_EVIDENCE_MISSING'].includes(group.code) ? <LazyDetails title={`Alle betroffenen Objekte und Befunde (${group.findings.length})`}>{() => <FindingGroupDetails findings={group.findings} />}</LazyDetails>
          : group.findings.map((finding, index) => <div key={index}>
            <p role={finding.severity === 'WARNING' ? 'status' : 'alert'}>{finding.message}</p>
            <ContextLinks refs={[finding.source, ...(finding.destinations ?? [])].filter(endpoint => endpoint && typeof endpoint.node_id === 'string').map(endpoint => ({ object_type: 'HardwareNode', id: String(endpoint!.node_id), name: 'Betroffenes Gerät öffnen' }))} projectId={projectId} />
            {finding.code && <details><summary>Technischer Befund</summary><code>{finding.code}</code>
              {finding.source && <Value value={{ Quelle: finding.source, Ziele: finding.destinations }} references={references} />}</details>}
          </div>)}
      </article>)}
    </section>}
    {complete && <LazyDetails title="Änderungen prüfen">{() => <>
      {review.pages > 1 && <nav aria-label="Änderungen durchblättern">
        <button type="button" disabled={review.page === 0} onClick={() => setPage(review.page - 1)}>Zurück</button>
        <span>Seite {review.page + 1} von {review.pages} · Änderungen {review.offset + 1}–{review.offset + review.changes.length} von {proposal.changes.length}</span>
        <button type="button" disabled={review.page + 1 === review.pages} onClick={() => setPage(review.page + 1)}>Weiter</button>
      </nav>}
      {review.changes.map((change, index) => <article key={`${proposal.revision}-${review.offset + index}`}>
        <h4>{change.action === "CREATE" ? "Anlegen" : change.action === "DELETE" ? "Löschen" : "Ändern"}: {String(change.data?.name ?? change.object_name ?? change.object_type)}</h4>
        <Value value={change.data ?? change.impact_analysis ?? change.object_id} references={references} />
      </article>)}
    </>}</LazyDetails>}
    {complete && !!proposal.assumptions.length && <details><summary>Annahmen ({proposal.assumptions.length})</summary><ul>{proposal.assumptions.map((item, index) => <li key={index}>{item}</li>)}</ul></details>}
    {busy && <p role="status">Freigabe und Übernahme werden verarbeitet …</p>}
    {!busy && <div className="engineering-proposal-actions">
      {['PROPOSED', 'VALIDATED', 'APPROVED', 'OUTDATED'].includes(proposal.status) && <button disabled={busy || !loaded} onClick={() => setEditing(value => !value)}>Bearbeiten</button>}
      {proposal.status === "VALIDATED" && (wizardReview
        ? <button disabled={busy || !loaded} onClick={() => void action("approveApply")}>Freigeben, übernehmen &amp; fortfahren</button>
        : <button disabled={busy || !loaded} onClick={() => void action("approve")}>Vorschlag freigeben</button>)}
      {proposal.status === "APPROVED" && (wizardReview
        ? <button disabled={busy || !loaded} onClick={() => void action("approveApply")}>Übernehmen &amp; fortfahren</button>
        : <button disabled={busy || !loaded} onClick={() => void action("apply")}>Ins Modell übernehmen</button>)}
      {["PROPOSED", "OUTDATED"].includes(proposal.status) && <button disabled={busy || !loaded} onClick={() => void action("validate")}>Erneut prüfen</button>}
      {["PROPOSED", "VALIDATED", "APPROVED", "OUTDATED"].includes(proposal.status) && <button disabled={busy || !loaded} onClick={() => void action("reject")}>Ablehnen</button>}
    </div>}
    {editing && complete && <form className="engineering-proposal-editor" onSubmit={e => { e.preventDefault(); void action('revise'); }}>
      <p>Eine bearbeitete Fassung wird neu validiert und benötigt eine neue Freigabe.</p>
      <label>Beschreibung<textarea required value={rationale} onChange={e => setRationale(e.target.value)} /></label>
      {review.changes.filter(change => change.data?.name).map((change, index) => <label key={change.local_ref ?? index}>{change.object_type}<input required maxLength={200} value={names[change.local_ref ?? ''] ?? String(change.data?.name)} onChange={e => setNames(current => ({ ...current, [change.local_ref ?? '']: e.target.value }))} /></label>)}
      <button type="submit" disabled={busy}>Bearbeitete Fassung prüfen</button><button type="button" onClick={() => setEditing(false)}>Abbrechen</button>
    </form>}
    {complete && <ContextLinks refs={proposal.canonical_ids.map((ref, index) => ({ ...ref, name: String(proposal.changes[index]?.data?.name ?? proposal.changes[index]?.object_name ?? ref.object_type) }))} projectId={projectId} />}
    {proposal.status === "APPLIED" && proposal.proposal_type === "NETWORK_BITRATE_UPDATE" && proposal.dependent_results ? <section aria-label="Ergebnis der LIN-Änderung">
      <strong>LIN-Netz {proposal.dependent_results.network_id}: {proposal.dependent_results.bitrate_bps.toLocaleString("de-DE")} bit/s</strong>
      <p>Folgeprüfungen — Kapazität und Timing: {proposal.dependent_results.capacity_status ?? "Ergebnis gespeichert"} · Preflight: {proposal.dependent_results.preflight_status ?? "Ergebnis gespeichert"}</p>
      {proposal.dependent_results.completion?.completed === false && <p role="status">{proposal.dependent_results.completion.failure?.message ?? "Die Änderung wurde übernommen; abhängige Ergebnisse sind noch offen."}</p>}
      <p>{proposal.dependent_results.preflight_ready_for_simulation ? "Simulation freigegeben" : "Simulation derzeit nicht freigegeben"} · {proposal.dependent_results.capacity_findings?.length ?? 0} Kapazitätsbefunde · {proposal.dependent_results.preflight_findings?.length ?? 0} Preflight-Befunde</p>
      <details><summary>Prüfevidenz</summary><Value value={{ capacity_snapshot_id: proposal.dependent_results.capacity_snapshot_id, preflight_snapshot_id: proposal.dependent_results.preflight_snapshot_id }} /></details>
    </section> : proposal.status === "APPLIED" && <p>{proposal.canonical_count ?? proposal.canonical_ids.length} Modellobjekte bestätigt.</p>}
    {error && <p role="alert">{error}</p>}
    {loadError && <p role="alert">{loadError}</p>}
  </section>;
}

function EngineeringQuestion({ question, projectId, onAnswer, wizardReview }: { question: InteractiveQuestion; projectId: string; onAnswer?: (answer: AgentInput) => void; wizardReview: boolean }) {
  const multiple = question.selection_mode === "MULTI";
  const [selected, setSelected] = useState<string[]>(() => question.recommended_options.length ? question.recommended_options : question.options.filter(o => o.recommended && !o.disabled).map(o => o.id));
  const [currentStatus, setCurrentStatus] = useState<string>(question.status);
  const [loaded, setLoaded] = useState(false);
  const editedSelectionRef = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    const refresh = async () => {
      try {
        const result = await readConversation(projectId, controller.signal, question.id);
        const current = result.data?.questions?.[question.id];
        if (current) {
          const context = readAssistantContext();
          const expected = result.data.selected_context;
          const refs = (items: Record<string, string>[]) => items.map(item => [item.id, item.object_type]).sort();
          const outdated = !wizardReview && current.status === 'OPEN' && !current.decision_key?.startsWith('goal:') && expected && (expected.active_view !== context.active_view || JSON.stringify(refs(expected.selected_object_refs)) !== JSON.stringify(refs(context.selected_object_refs)));
          setCurrentStatus(outdated ? 'OUTDATED' : current.status);
          setSelected(local => reconcileQuestionSelection(local, current.status, current.selected_options, editedSelectionRef.current));
          setLoaded(true);
        }
        else { setCurrentStatus('OUTDATED'); setLoaded(true); }
      } catch { if (!controller.signal.aborted) setLoaded(false); }
    };
    void refresh();
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') void refresh(); }, 5000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [projectId, question.id, wizardReview]);
  const labels: Record<string, string> = { OPEN: 'Entscheidung offen', ANSWERED: 'Beantwortet', SKIPPED: 'Übersprungen', EXPIRED: 'Abgelaufen', OUTDATED: 'Kontext geändert · neu klären' };
  return <section className="engineering-question-card">
    <p className="muted" role="status">{loaded ? labels[currentStatus] : 'Gesprächsstand wird geprüft …'} · {question.engineering_impact === 'CRITICAL' ? 'Architekturrelevant' : question.required ? 'Erforderlich' : 'Optional'}</p>
    <fieldset className="engineering-agent-question" disabled={!loaded || currentStatus !== 'OPEN' || !onAnswer}>
      <legend>{question.question}</legend>
      {question.description && <p>{question.description}</p>}
      {question.options.map(option => <div className="engineering-option" key={option.id}>
        <label>
          <input type={multiple ? "checkbox" : "radio"} name={question.id} disabled={option.disabled} checked={selected.includes(option.id)}
            aria-describedby={`${question.id}-${option.id}-description`}
            onChange={() => { editedSelectionRef.current = true; setSelected(current => multiple ? current.includes(option.id) ? current.filter(value => value !== option.id) : [...current, option.id] : [option.id]); }} />
          <span>{option.label}{option.recommended && <small className="engineering-recommended">Empfohlen</small>}</span>
        </label>
        {option.description && <p id={`${question.id}-${option.id}-description`}>{option.description}</p>}
        {option.reason && <LazyDetails title="Warum?">{() => <p>{option.reason}</p>}</LazyDetails>}
      </div>)}
      <button type="button" disabled={!selected.length} onClick={() => onAnswer?.({ type: 'QUESTION_ANSWER', question_id: question.id, selected_options: selected })}>Auswahl übernehmen</button>
      {!question.required && <button type="button" onClick={() => onAnswer?.({ type: 'SKIP_QUESTION', question_id: question.id, selected_options: [] })}>Überspringen</button>}
    </fieldset>
    <ContextLinks refs={question.context_refs} projectId={projectId} />
  </section>;
}

function FindingDecision({ event, projectId, onAnswer }: { event: EngineeringAgentEvent; projectId: string; onAnswer?: (answer: AgentInput) => void }) {
  const [choice, setChoice] = useState('MITIGATE');
  const [rationale, setRationale] = useState('');
  const [review, setReview] = useState(true);
  const [status, setStatus] = useState('Offen');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const refresh = () => readConversation(projectId, controller.signal)
      .then(r => { const decision = r.data?.decisions?.[event.id ?? '']; if (decision) setStatus(decision.status); }).catch(() => {});
    void refresh(); const timer = window.setInterval(refresh, 10000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [event.id, projectId]);
  const reviewKey = JSON.stringify([projectId, event.id]);
  const reviewLife = useRef(createReviewLeaseSlot(reviewKey));
  useLayoutEffect(() => {
    const dispose = reviewLife.current.mount(reviewKey);
    setBusy(false); setError('');
    return dispose;
  }, [reviewKey]);
  async function save() {
    const lease = reviewLife.current.capture();
    const isCurrent = () => reviewLife.current.isCurrent(lease, reviewKey) && readActiveProjectId() === projectId;
    setBusy(true); setError('');
    try {
      const session = await requestReviewSession().then(r => r.json());
      if (!isCurrent()) return;
      const response = await fetchReviewMutation(`/api/engineering/agent/findings/${encodeURIComponent(event.id ?? '')}/decision`, {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-ID': projectId, 'X-Human-Review': 'confirmed', 'X-Review-CSRF': session.csrf_token },
        body: JSON.stringify({ decision: choice, rationale, review_on_change: review }),
      }, { isCurrent: isCurrent });
      const result = await response.json();
      if (!isCurrent()) return;
      if (!response.ok || !result.success) throw new Error(result.findings?.[0]?.message ?? 'Entscheidung konnte nicht gespeichert werden.');
      setStatus(result.data.status);
      if (choice === 'MITIGATE' && event.id) onAnswer?.({type:'FINDING_ACTION', finding_id:event.id});
    } catch (cause) { if (isCurrent()) setError(cause instanceof Error ? cause.message : 'Speichern fehlgeschlagen.'); }
    finally { if (isCurrent()) setBusy(false); }
  }
  const states: Record<string, string> = { MITIGATE: 'Abhilfe angefordert', ACCEPTED_RISK: 'Risiko akzeptiert', DEFERRED: 'Zurückgestellt', NEEDS_REVIEW: 'Modell geändert · erneute Prüfung erforderlich' };
  return <LazyDetails title={`Entscheidung: ${states[status] ?? status}`}>{() => <div>
    <label>Umgang mit dem Finding<select value={choice} onChange={e => setChoice(e.target.value)}><option value="MITIGATE">Maßnahme vorschlagen</option><option value="ACCEPTED_RISK">Risiko akzeptieren</option><option value="DEFERRED">Später prüfen</option></select></label>
    <label>Begründung<textarea value={rationale} onChange={e => setRationale(e.target.value)} maxLength={4000} /></label>
    <label><input type="checkbox" checked={review} onChange={e => setReview(e.target.checked)} />Bei Architekturänderung erneut prüfen</label>
    <button disabled={busy || (choice === 'MITIGATE' && !onAnswer) || (choice === 'ACCEPTED_RISK' && rationale.trim().length < 10)} onClick={() => void save()}>Entscheidung speichern</button>
    {error && <p role="alert">{error}</p>}
  </div>}</LazyDetails>;
}

export function ProjectDraftWorkspace({ projectId, draftId }: { projectId: string; draftId: string }) {
  const [proposal, setProposal] = useState<EngineeringProposal | null>(null);
  useEffect(() => setProposal(null), [projectId, draftId]);
  return <><ProjectDraftEditor projectId={projectId} draftId={draftId} onProposal={setProposal} />
    {proposal && <ProposalReview key={`${projectId}:${proposal.proposal_id}`} initial={proposal} projectId={projectId} />}</>;
}

export function EngineeringAgentEventCard({ event, projectId, onAnswer, onRetry, onStartCapability, wizardReview = false, onProposalChange, onReviewBusyChange }: { event: EngineeringAgentEvent; projectId: string; onAnswer?: (answer: AgentInput) => void; onRetry?: () => void; onStartCapability?: (prompt: string) => void; wizardReview?: boolean; onProposalChange?: (proposal: EngineeringProposal) => void; onReviewBusyChange?: (busy: boolean) => void }) {
  const [draftProposal, setDraftProposal] = useState<EngineeringProposal | null>(null);
  useEffect(() => setDraftProposal(null), [projectId, event.id]);
  event = useGoalResponse(event, projectId);
  if (event.type === 'CONTEXT' || event.type === 'HEARTBEAT') return null;
  if (event.type === "APPROVAL" && event.proposal) return <ProposalReview initial={event.proposal} projectId={projectId} wizardReview={wizardReview} onProposalChange={onProposalChange} onReviewBusyChange={onReviewBusyChange} />;
  if (event.question) return <section data-response-type={event.type}>{event.title && <h4>{event.title}</h4>}{event.recommendation && <LazyDetails title="Empfehlung im Detail">{() => <Value value={event.recommendation} />}</LazyDetails>}<EngineeringQuestion key={event.question.id} question={event.question} projectId={projectId} onAnswer={onAnswer} wizardReview={wizardReview} /></section>;
  const text = event.text ?? '';
  const summary = text.length > 700 ? `${text.slice(0, 700)}…` : text;
  return <section className={`engineering-response is-${event.type.toLowerCase()}`} data-response-type={event.type}>
    {event.title && <h4>{event.title}</h4>}
    {!!event.outputs?.length && <EngineeringOutputs outputs={event.outputs} projectId={projectId} />}
    <p role={event.type === 'ERROR' ? 'alert' : event.type === 'PROGRESS' ? 'status' : undefined}>{summary}</p>
    {event.metadata?.hardware_facts_required === true && typeof event.workload?.workload_id === 'string' && <GoalHardwareFacts projectId={projectId} workloadId={event.workload.workload_id} onContinue={onAnswer ? () => onAnswer({type: 'RESUME'}) : undefined} />}
    {text.length > 700 && <LazyDetails title="Vollständige Antwort">{() => <p>{text}</p>}</LazyDetails>}
    {event.type === 'FINDING' && <><small>{event.severity || 'Hinweis'}</small><FindingDecision event={event} projectId={projectId} onAnswer={onAnswer} /></>}
    {!!event.progress?.length && <ol className="engineering-progress">{event.progress.map((step, i) => <li key={i} data-status={step.status}>{step.status === 'done' ? '✓' : step.status === 'active' ? '◉' : '○'} {step.label}</li>)}</ol>}
    {event.type === 'PROGRESS' && Boolean(event.workload?.workload_id) && <LazyDetails title="Arbeitsauftrag im Detail">{() => String(event.workload!.workload_id).startsWith('goal-')
      ? <Value value={{ Auftrag: event.workload, Schritte: event.progress }} />
      : <WorkloadProgress reviewViaAgent projectId={projectId} workloadId={String(event.workload!.workload_id)} initial={event.workload} />}</LazyDetails>}
    {event.recommendation && <LazyDetails title="Empfehlung im Detail">{() => <Value value={event.recommendation} />}</LazyDetails>}
    <ContextLinks refs={event.context_refs ?? []} projectId={projectId} />
    {event.type === 'ERROR' && <button type="button" disabled={!onRetry} onClick={onRetry}>Erneut versuchen</button>}
    {['BACKGROUND_PAUSED', 'OUTPUT_PENDING'].includes(event.status ?? '') && <button type="button" disabled={!onAnswer} onClick={() => onAnswer?.({type: 'RESUME'})}>Auftrag fortsetzen</button>}
    {(event.type === 'RESULT' || text.length > 700 || Boolean(event.metadata?.detail_id)) && <ContextLinks refs={[{ object_type: 'Workspace', name: 'Ausführliche Auswertung öffnen', ...(event.metadata?.detail_id ? {id:String(event.metadata.detail_id)} : {}) }]} projectId={projectId} />}
    <ContextLinks refs={(event.actions ?? []).filter(action => action.type === 'NAVIGATE' && typeof action.object_type === 'string').map(action => ({object_type:String(action.object_type),id:String(action.object_id ?? ''),name:String(action.label ?? 'Objekt öffnen')}))} projectId={projectId} />
    {event.metadata?.details != null && <LazyDetails title="Technische Details">{() => <Value value={event.metadata?.details} />}</LazyDetails>}
    {typeof event.metadata?.project_draft_id === 'string' && <ProjectDraftEditor projectId={projectId} draftId={event.metadata.project_draft_id} onProposal={setDraftProposal} />}
    {draftProposal && <ProposalReview key={`${projectId}:${draftProposal.proposal_id}`} initial={draftProposal} projectId={projectId} />}
    <AssistantCapabilityCards actions={event.actions ?? []} projectId={projectId} onStart={onStartCapability} />
  </section>;
}
