"use client";
import { useEffect, useRef, useState } from "react";
import { getKnowledgeConcepts, getKnowledgeSources, searchKnowledge, stageKnowledgeSource, reviewKnowledgeSource, type KnowledgeConcept, type KnowledgeSource, type KnowledgeSearch } from "@/features/workflow/lib/workflow-api";
import { emptyConcept, sourceConcepts, spanFromSelection, type ConceptDraft } from "@/features/workflow/lib/knowledge-form";
import { evidenceRows, relationshipLabels } from "@/features/workflow/lib/knowledge-presenter";
import type { KnowledgeEvidence } from "@/features/workflow/lib/workflow-api";
import styles from "./knowledge-panel.module.css";

export function KnowledgePanel({projectId}:{projectId:string}) {
  const [concepts,setConcepts] = useState<KnowledgeConcept[]>([]);
  const [sources,setSources] = useState<KnowledgeSource[]>([]);
  const [loadState,setLoadState] = useState<"LOADING"|"READY"|"UNAVAILABLE">("LOADING");
  const [query,setQuery] = useState("");
  const [result,setResult] = useState<KnowledgeSearch|null>(null);
  const [searchState,setSearchState] = useState<"IDLE"|"LOADING"|"READY"|"UNAVAILABLE">("IDLE");
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [form,setForm] = useState({name:"",text:"",revision:"",source_uri:""});
  const [drafts,setDrafts] = useState<ConceptDraft[]>([]);
  const [selection,setSelection] = useState<{quote:string;start:string;end:string}|null>(null);
  const [review,setReview] = useState<Record<string,{actor:string;reason:string}>>({});
  const lifecycle = useRef<AbortController|null>(null);
  const search = useRef<AbortController|null>(null);
  const epoch = useRef(0);
  useEffect(() => {
    const controller = new AbortController(); lifecycle.current = controller; const current = ++epoch.current;
    setBusy(false); setLoadState("LOADING"); setConcepts([]); setSources([]); setQuery(""); setResult(null); setSearchState("IDLE"); setError(""); setForm({name:"",text:"",revision:"",source_uri:""}); setDrafts([]); setSelection(null); setReview({});
    Promise.all([getKnowledgeConcepts(projectId,controller.signal),getKnowledgeSources(projectId,controller.signal)])
      .then(([c,s]) => { if (!controller.signal.aborted && epoch.current === current) {setConcepts(c.items);setSources(s.items);setLoadState("READY");} })
      .catch(caught => { if (!controller.signal.aborted && epoch.current === current) {setLoadState("UNAVAILABLE");setError(caught instanceof Error ? caught.message : "Wissensquellen nicht verfügbar.");} });
    return () => { controller.abort(); search.current?.abort(); epoch.current += 1; };
  },[projectId]);
  async function reload(signal:AbortSignal, current:number) {
    try {
      const [c,s] = await Promise.all([getKnowledgeConcepts(projectId,signal),getKnowledgeSources(projectId,signal)]);
      if (!signal.aborted && epoch.current === current) {setConcepts(c.items);setSources(s.items);setLoadState("READY");}
    } catch (caught) {
      if (!signal.aborted && epoch.current === current) setLoadState("UNAVAILABLE");
      throw caught;
    }
  }
  async function save() {
    const controller=lifecycle.current; if (!controller || busy) return; const current=epoch.current;
    setBusy(true);setError("");
    try {const entries=sourceConcepts(form.text,drafts); await stageKnowledgeSource(projectId,{...form,scope:"project_private",concepts:entries},controller.signal); if (epoch.current !== current || controller.signal.aborted) return; setForm({name:"",text:"",revision:"",source_uri:""});setDrafts([]);await reload(controller.signal,current);}
    catch(caught){if (!controller.signal.aborted && epoch.current === current) setError(caught instanceof Error?caught.message:"Quelle konnte nicht gespeichert werden.");}
    finally{if (!controller.signal.aborted && epoch.current === current) setBusy(false);}
  }
  async function decide(item:KnowledgeSource,status:"ACCEPTED"|"REJECTED"|"SUPERSEDED") {
    const controller=lifecycle.current, decision=review[item.proposal_id];if (!controller || busy || !decision?.actor.trim() || !decision.reason.trim()) return; const current=epoch.current;
    setBusy(true);setError("");
    try {await reviewKnowledgeSource(projectId,item.proposal_id,{status,actor:decision.actor,reason:decision.reason,expected_updated_at:item.updated_at,confirmed_review:true},controller.signal);await reload(controller.signal,current);}
    catch(caught){if(!controller.signal.aborted && epoch.current===current)setError(caught instanceof Error?caught.message:"Quellenprüfung fehlgeschlagen.");}
    finally{if(!controller.signal.aborted && epoch.current===current)setBusy(false);}
  }
  async function runSearch() {
    if(!query.trim())return; search.current?.abort();const controller=new AbortController();search.current=controller;const current=epoch.current;setSearchState("LOADING");setResult(null);
    try {const value=await searchKnowledge(projectId,query,controller.signal);if(!controller.signal.aborted&&epoch.current===current){setResult(value);setSearchState("READY");}}
    catch {if(!controller.signal.aborted&&epoch.current===current)setSearchState("UNAVAILABLE");}
  }
  function updateConcept(index:number, change:Partial<ConceptDraft>) {setDrafts(rows=>rows.map((row,i)=>i===index?{...row,...change}:row));}
  const options = [
    ...concepts.map(item=>({id:item.id,label:item.display_name})),
    ...drafts.filter(row=>!concepts.some(item=>item.id===row.key)).map((row,index)=>({id:row.key,label:row.name || `Neuer Begriff ${index+1}`})),
  ];
  const conceptName = (id:string) => options.find(option=>option.id===id)?.label ?? id;
  return <section aria-label="Engineering-Wissen" className={`intelligence-section ${styles.panel}`}>
    <h2>Engineering-Wissen</h2><p>Quellen sind projektprivat und erst nach ausdrücklicher Quellenprüfung für die Wissenssuche vorgesehen. Vorschläge begründen keine Geräte, Mengen, Buszuordnungen oder technische Freigaben.</p>{error&&<p role="alert">{error}</p>}
    <details><summary>Begriffe und Beziehungen anzeigen ({loadState === "READY" ? concepts.length : "offen"})</summary>
      {loadState==="LOADING"?<p>Begriffe werden geladen.</p>:loadState==="UNAVAILABLE"?<p>Begriffe nicht verfügbar; Bestand unbekannt.</p>:concepts.length===0?<p>Keine Begriffe geladen.</p>:
      <div className={styles.tableWrap}><table><thead><tr><th>Begriff</th><th>Definition</th><th>Familie</th><th>Synonyme</th><th>Beziehungen und Fundstellen</th></tr></thead><tbody>{concepts.map(item=><tr key={item.id}><td>{item.display_name}</td><td>{item.description}</td><td>{item.parent_concept_id?conceptName(item.parent_concept_id):"Offen"}</td><td>{item.aliases.join(", ")||"Keine"}</td><td>{item.relations?.length ? item.relations.map((relation,index)=><div key={index}><strong>{relationshipLabels[relation.type]??"Beziehung"} {conceptName(relation.target)}</strong><Evidence value={relation.evidence} reviewStatus={item.status}/></div>) : "Keine"}</td></tr>)}</tbody></table></div>}
    </details>
    <details><summary>Projektquelle vorschlagen</summary><div className={styles.controls}>
      <label>Quellenname <input value={form.name} onChange={event=>setForm({...form,name:event.target.value})}/></label>
      <label>Revision <input value={form.revision} onChange={event=>setForm({...form,revision:event.target.value})}/></label>
      <label>Herkunft <input value={form.source_uri} onChange={event=>setForm({...form,source_uri:event.target.value})}/></label>
      <label>Vollständiger Quelltext <textarea value={form.text} onChange={event=>{setForm({...form,text:event.target.value});setSelection(null);}} onSelect={event=>{try {setSelection(spanFromSelection(form.text,event.currentTarget.selectionStart,event.currentTarget.selectionEnd));} catch {setSelection(null);}}}/></label>
    </div>
    <button className="button secondary tiny" type="button" onClick={()=>setDrafts([...drafts,emptyConcept()])}>Begriff ergänzen</button>{drafts.map((row,index)=><fieldset key={index} className={styles.controls}><legend>Begriff {index+1}</legend>
      <button className="button secondary tiny" type="button" disabled={!selection} onClick={()=>selection&&updateConcept(index,selection)}>Markierung als Fundstelle verwenden</button>
      {([['name','Name'],['definition','Definition'],['aliases','Synonyme, durch Komma getrennt'],['quote','Wörtliches Zitat'],['start','Zeichenanfang (Unicode)'],['end','Zeichenende (Unicode)']] as const).map(([field,label])=><label key={field}>{label} <input value={row[field]} onChange={event=>updateConcept(index,{[field]:event.target.value})}/></label>)}
      <label>Familie <select value={row.parent} onChange={event=>updateConcept(index,{parent:event.target.value})}><option value="">Bitte auswählen</option>{options.filter(option=>option.id!==row.key).map(option=><option key={option.id} value={option.id}>{option.label}</option>)}</select></label>
      <details><summary>Technische Kennung bei Bedarf ändern</summary><p>Eine Änderung kann bestehende Bezüge auf diesen Begriff ungültig machen.</p><label>Technische Kennung <input value={row.key} onChange={event=>updateConcept(index,{key:event.target.value})}/></label></details>
      <button className="button secondary tiny" type="button" onClick={()=>updateConcept(index,{relations:[...row.relations,{type:"",target:"",quote:"",start:"",end:""}]})}>Beziehung ergänzen</button>
      {row.relations.map((relation,j)=><fieldset key={j} className={styles.controls}><legend>Beziehung {j+1}</legend><button className="button secondary tiny" type="button" disabled={!selection} onClick={()=>selection&&updateConcept(index,{relations:row.relations.map((r,k)=>k===j?{...r,...selection}:r)})}>Markierung als Fundstelle verwenden</button>
        <label>Beziehungsart <select value={relation.type} onChange={event=>updateConcept(index,{relations:row.relations.map((r,k)=>k===j?{...r,type:event.target.value}:r)})}><option value="">Bitte auswählen</option>{Object.entries(relationshipLabels).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
        <label>Zielbegriff <select value={relation.target} onChange={event=>updateConcept(index,{relations:row.relations.map((r,k)=>k===j?{...r,target:event.target.value}:r)})}><option value="">Bitte auswählen</option>{options.map(option=><option key={option.id} value={option.id}>{option.label}</option>)}</select></label>
        {([['quote','Wörtliches Zitat'],['start','Zeichenanfang (Unicode)'],['end','Zeichenende (Unicode)']] as const).map(([field,label])=><label key={field}>{label} <input value={relation[field]} onChange={event=>updateConcept(index,{relations:row.relations.map((r,k)=>k===j?{...r,[field]:event.target.value}:r)})}/></label>)}
        <button className="button secondary tiny" type="button" onClick={()=>updateConcept(index,{relations:row.relations.filter((_,k)=>k!==j)})}>Beziehung entfernen</button></fieldset>)}
      <button className="button secondary tiny" type="button" onClick={()=>setDrafts(drafts.filter((_,i)=>i!==index))}>Begriff entfernen</button></fieldset>)}
    <button className="button primary" type="button" disabled={busy||!form.name||!form.text||!form.revision||!form.source_uri} onClick={()=>void save()}>Quelle zur Prüfung speichern</button></details>
    <details><summary>Quellenprüfung ({loadState === "READY" ? sources.length : "offen"})</summary>{loadState==="LOADING"?<p>Quellen werden geladen.</p>:loadState==="UNAVAILABLE"?<p>Quellen nicht verfügbar; Bestand unbekannt.</p>:sources.length===0?<p>Keine Quellen vorhanden.</p>:sources.map(item=><article key={item.proposal_id} className={styles.source}><h4>{item.provenance.knowledge_source.name}</h4><p>Status: {item.status} · Revision {item.provenance.knowledge_source.revision} · {item.provenance.knowledge_source.scope}</p><p className={styles.breakable}>Herkunft: {item.provenance.knowledge_source.source_uri} · Prüfsumme {item.provenance.knowledge_source.source_sha256}</p><details><summary>Quelltext anzeigen</summary><p className={styles.sourceText}>{item.provenance.knowledge_source.text}</p></details><div className={styles.controls}><label>Prüfende Person <input value={review[item.proposal_id]?.actor??""} onChange={event=>setReview({...review,[item.proposal_id]:{actor:event.target.value,reason:review[item.proposal_id]?.reason??""}})}/></label><label>Begründung <input value={review[item.proposal_id]?.reason??""} onChange={event=>setReview({...review,[item.proposal_id]:{actor:review[item.proposal_id]?.actor??"",reason:event.target.value}})}/></label></div>{([['ACCEPTED','Quelle bestätigen'],['REJECTED','Quelle ablehnen'],['SUPERSEDED','Archivieren']] as const).map(([status,label])=><button className="button secondary tiny" key={status} type="button" disabled={busy||!review[item.proposal_id]?.actor.trim()||!review[item.proposal_id]?.reason.trim()} onClick={()=>void decide(item,status)}>{label}</button>)}</article>)}</details>
    <h3>Wissenssuche</h3><div className={styles.controls}><label>Suchbegriff <input value={query} onChange={event=>{search.current?.abort();setQuery(event.target.value);setResult(null);setSearchState("IDLE");}}/></label><button className="button secondary" type="button" disabled={!query.trim()||searchState==="LOADING"} onClick={()=>void runSearch()}>Suchen</button></div>
    {searchState==="UNAVAILABLE"&&<p role="status">Wissenssuche nicht verfügbar; Ergebnis unbekannt.</p>}
    {searchState==="READY"&&result&&(result.items.length===0?<p>Kein Treffer für diese Suche.</p>:<ul>{result.items.map((item,index)=><li key={`${item.object_id}-${index}`}><strong>{item.object_type}</strong> · {item.text}<Evidence value={item.metadata} source={item.source}/>{item.evidence?.map((evidence,i)=><Evidence key={i} value={evidence} source={item.source}/>)}</li>)}</ul>)}
    {result?.index&&<dl className={`overview-list ${styles.breakable}`}><div><dt>Speicher</dt><dd>{result.index.storage??"Unbekannt"}</dd></div><div><dt>Indexraum</dt><dd>{result.index.space??"Unbekannt"}</dd></div><div><dt>Generation</dt><dd>{result.index.generation??"Unbekannt"}</dd></div><div><dt>Embedding-Anbieter</dt><dd>{result.index.embedding?.provider??"Unbekannt"}</dd></div><div><dt>Modell</dt><dd>{result.index.embedding?.model??"Unbekannt"}</dd></div><div><dt>Revision</dt><dd>{result.index.embedding?.revision??"Unbekannt"}</dd></div><div><dt>Dimension</dt><dd>{result.index.embedding?.dimensions??"Unbekannt"}</dd></div><div><dt>Verfahren</dt><dd>{result.index.embedding?.implementation??"Unbekannt"}</dd></div></dl>}
  </section>;
}

function Evidence({value,source,reviewStatus}:{value?:KnowledgeEvidence;source?:string;reviewStatus?:string}) {
  return <dl className={`overview-list ${styles.evidence}`}>{evidenceRows(value,source,reviewStatus).map(row=><div key={row.label}><dt>{row.label}</dt><dd>{row.value}</dd></div>)}</dl>;
}
