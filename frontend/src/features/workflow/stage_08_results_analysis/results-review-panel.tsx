"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { listAllEngineeringObjects } from "@/shared/api/engineering-api";
import type { EngineeringObject, EngineeringObjectType, EngineeringResource } from "@/shared/api/types";
import { comparisonRows } from "./results-review-comparison";
import { getResultsReview, updateResultsReview, type ResultsReview } from "@/features/workflow/lib/workflow-api";

const resources: Record<string, EngineeringResource> = { HardwareNode:"hardware-nodes", Function:"functions", Interface:"interfaces", Message:"messages", Signal:"signals" };
const objectLabels: Record<string, string> = { HardwareNode:"Gerät", Function:"Funktion", Interface:"Schnittstelle", Message:"Nachricht", Signal:"Signal" };

const answers = [["CONFIRMED", "Bestätigt"], ["INCORRECT", "Fehlerhaft"], ["REQUIREMENT_CHANGED", "Anforderung geändert"], ["UNKNOWN", "Nicht beurteilbar"]] as const;
const reasons = [["EXTERNAL_CHANGE", "Neue oder geänderte Anforderung"], ["CORRECTION", "Korrektur eines Vorschlags"], ["ALTERNATIVE", "Zulässige Alternative"], ["MISSING_INFORMATION", "Offene Information ergänzt"], ["UNDECIDED", "Versuch oder noch unklar"]] as const;

export function ResultsReviewPanel({ projectId, snapshotId }: { projectId: string; snapshotId: string }) {
  const [review, setReview] = useState<ResultsReview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [actor, setActor] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [objectType, setObjectType] = useState("HardwareNode");
  const [objectId, setObjectId] = useState("");
  const [objects, setObjects] = useState<EngineeringObject[]>([]);
  const [objectsError, setObjectsError] = useState("");
  const [before, setBefore] = useState("");
  const [after, setAfter] = useState("");
  const [reason, setReason] = useState("UNDECIDED");
  const pending = useRef<{signature:string; key:string} | null>(null);
  const generation = useRef(0);
  const load = useCallback(async () => {
    const epoch = ++generation.current;
    try {
      const data = await getResultsReview(projectId);
      if (epoch === generation.current) { setReview(data.review); setError(""); }
    } catch (caught) { if (epoch === generation.current) setError(caught instanceof Error ? caught.message : "Prüfung nicht verfügbar."); }
  }, [projectId]);
  useEffect(() => { setReview(null); void load(); return () => { generation.current += 1; }; }, [load, snapshotId]);
  useEffect(() => {
    let current = true;
    setObjects([]); setObjectsError(""); setObjectId(""); setBefore(""); setAfter("");
    void Promise.all(Object.values(resources).map(resource => listAllEngineeringObjects(resource, projectId)))
      .then(pages => { if (current) setObjects(pages.flat()); })
      .catch(() => { if (current) setObjectsError("Objekte konnten nicht geladen werden. Bitte erneut öffnen."); });
    return () => { current = false; };
  }, [projectId, snapshotId]);
  const send = async (operation:string, payload:Record<string,unknown>) => {
    if (busy || !actor.trim()) return;
    const revision = review?.revision ?? 0;
    const signature = JSON.stringify([projectId, operation, payload, revision, actor]);
    const key = pending.current?.signature === signature ? pending.current.key : crypto.randomUUID();
    pending.current = {signature, key};
    setBusy(true); setError("");
    try {
      await updateResultsReview(projectId, operation, payload, revision, key, actor);
      pending.current = null;
      await load();
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Prüfung konnte nicht gespeichert werden."); }
    finally { setBusy(false); }
  };
  const current = review?.binding.snapshot_id === snapshotId;
  const confirmed = review?.questions.filter(q => q.freshness === "CURRENT" && review.answers[q.id]?.answer === "CONFIRMED").length ?? 0;
  return <section aria-label="Fachliche Abschlussprüfung">
    <h3>Fachliche Abschlussprüfung</h3>
    <p>Bestätigungen sind fachliche Rückmeldungen und ersetzen keine technischen Prüfungen, Simulation oder Freigabe.</p>
    {error && <p role="alert">{error}</p>}
    <label>Prüfende Person <input value={actor} onChange={event => setActor(event.target.value)} /></label>
    {!review || !current ? <div><p>{review ? "Die gespeicherte Prüfung gehört zu einem anderen Simulationslauf." : "Für diesen Lauf liegt noch keine Prüfung vor."}</p><button disabled={busy || !actor.trim()} type="button" onClick={() => void send("create", {snapshot_id:snapshotId})}>Prüfung für diesen Lauf erstellen</button></div> : <>
      <p>{confirmed} von {review.questions.length} Prüfpunkten aktuell bestätigt. Unklare oder veraltete Antworten bleiben offen.</p>
      {review.questions.map(question => <fieldset key={question.id} disabled={busy || !actor.trim()}>
        <legend>{question.label}</legend>
        <p>{question.object_type && <>Objekt: {question.object_type} · {question.object_id} · Version {question.revision}. </>}Risiko: {question.risk ?? "allgemein"} · Quellenstand: {question.freshness ?? "UNKNOWN"}</p>
        {!!question.source_refs?.length ? <ul>{question.source_refs.map((source, i) => <li key={`${source.source_sha256}-${i}`}><span>{source.source_quote || "Quelltext nicht verfügbar"}</span> · Quelle {source.source_sha256} {source.source_context.join(" / ")}</li>)}</ul> : <p>Konkrete Quelle nicht nachgewiesen.</p>}
        {!!question.evidence_refs?.length && <ul>{question.evidence_refs.map((e, i) => <li key={`${e.code}-${i}`}>{e.analysis_type}: {e.code} · {e.severity}</li>)}</ul>}
        <label>Antwort <select value={values[question.id] ?? review.answers[question.id]?.answer ?? ""} onChange={event => setValues({...values, [question.id]:event.target.value})}><option value="">Bitte auswählen</option>{answers.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Begründung <textarea value={notes[question.id] ?? review.answers[question.id]?.reason ?? ""} onChange={event => setNotes({...notes, [question.id]:event.target.value})} /></label>
        <button type="button" disabled={!values[question.id]} onClick={() => void send("answer", {question_id:question.id, answer:values[question.id], reason:notes[question.id] ?? ""})}>Antwort speichern</button>
        <button type="button" disabled={!review.answers[question.id] || review.answers[question.id].answer === "UNKNOWN" || question.freshness !== "CURRENT"} onClick={() => void send("experience", {question_id:question.id})}>Als Erfahrung zur Prüfung vorschlagen</button>
      </fieldset>)}
      <h4>Gespeicherte Änderung erläutern</h4>
      <p>Nur vorhandene Objektversionen können miteinander verbunden werden. Der Anlass allein beweist keinen Fehler.</p>
      <label>Objektart <select value={objectType} onChange={event => { setObjectType(event.target.value); setObjectId(""); setBefore(""); setAfter(""); }}>{Object.entries(objectLabels).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      {objectsError && <p role="alert">{objectsError}</p>}
      <label>Objekt <select value={objectId} onChange={event => { setObjectId(event.target.value); setBefore(""); setAfter(""); }}><option value="">Bitte auswählen</option>{objects.filter(item => item.object_type === objectType as EngineeringObjectType).map(item => <option key={item.id} value={item.id}>{item.name} · {item.id}</option>)}</select></label>
      <label>Version vorher <input type="number" min="1" value={before} onChange={event => setBefore(event.target.value)} /></label>
      <label>Version nachher <input type="number" min="1" value={after} onChange={event => setAfter(event.target.value)} /></label>
      <label>Anlass <select value={reason} onChange={event => setReason(event.target.value)}>{reasons.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Hinweis <textarea value={notes.change ?? ""} onChange={event => setNotes({...notes, change:event.target.value})} /></label>
      <button disabled={busy || !actor.trim() || !objectId || !before || !after} type="button" onClick={() => void send("change", {object_type:objectType, object_id:objectId, before_version:Number(before), after_version:Number(after), reason, note:notes.change ?? ""})}>Änderungsanlass speichern</button>
      {review.changes.map((change, index) => <div key={`${change.object_id}-${index}`}><p>{change.object_type}: {change.before.name ?? change.object_id} · Version {change.before_version} → {change.after.name ?? change.object_id} · Version {change.after_version}</p><ChangeComparison objectType={change.object_type} before={change.before} after={change.after} objects={objects} /><p>Anlass: {reasons.find(([value]) => value === change.reason)?.[1] ?? "Offen"}. {change.note}</p><label>Anlass ändern <select value={values[`change-${index}`] ?? change.reason} onChange={event => setValues({...values, [`change-${index}`]:event.target.value})}>{reasons.map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label><button disabled={busy || !values[`change-${index}`]} type="button" onClick={() => void send("reclassify", {change_index:index, reason:values[`change-${index}`]})}>Anlass aktualisieren</button><button disabled={busy || change.reason === "UNDECIDED"} type="button" onClick={() => void send("experience", {change_index:index})}>Änderung als Erfahrung zur Prüfung vorschlagen</button></div>)}
    </>}
  </section>;
}

function ChangeComparison({ objectType, before, after, objects }: { objectType:string; before:unknown; after:unknown; objects:EngineeringObject[] }) {
  const names = Object.fromEntries(objects.map(item => [item.id, item.name]));
  const rows = comparisonRows(objectType, before, after, names);
  return <div><table><caption>Fachlicher Änderungsvergleich</caption><thead><tr><th>Merkmal</th><th>Vorher</th><th>Nachher</th></tr></thead><tbody>{rows.map(row => <tr key={row.label}><th scope="row">{row.label}</th><td>{row.before}</td><td>{row.after}</td></tr>)}</tbody></table>{!rows.length && <p>Für die dargestellten Merkmale ist keine Änderung erkennbar.</p>}<p>Weitere Merkmale sind hier nicht dargestellt; bitte bei Bedarf im Objekteditor prüfen.</p></div>;
}
