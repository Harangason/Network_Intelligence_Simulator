import type { KnowledgeConceptInput } from "./workflow-api";
export type ConceptDraft = {key:string; name:string; definition:string; parent:string; aliases:string; quote:string; start:string; end:string; relations:Array<{type:string; target:string; quote:string; start:string; end:string}>};
export const emptyConcept = ():ConceptDraft => ({key:`concept_${Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("")}`,name:"",definition:"",parent:"",aliases:"",quote:"",start:"",end:"",relations:[]});
function span(text:string, quote:string, start:string, end:string) {
  if (!/^\d+$/.test(start) || !/^\d+$/.test(end)) throw new Error("Anfang und Ende der Fundstelle müssen ganze Zahlen sein.");
  const a=Number(start), b=Number(end);
  if (!quote || a >= b || Array.from(text).slice(a,b).join("") !== quote) throw new Error("Fundstelle und Originaltext stimmen nicht überein.");
  return {quote,start:a,end:b};
}
export function sourceConcepts(text:string, drafts:ConceptDraft[]):KnowledgeConceptInput[] {
  return drafts.map(row => {
    if (!/^[A-Za-z][A-Za-z0-9._-]{0,80}$/.test(row.key.trim()) || !row.name.trim() || !row.definition.trim() || !row.parent.trim()) throw new Error("Gültige Kennung, Name, Definition und registrierte Familie sind erforderlich.");
    return {key:row.key.trim(), name:row.name.trim(), definition:row.definition.trim(), parent:row.parent.trim(), aliases:row.aliases.split(",").map(x=>x.trim()).filter(Boolean), ...span(text,row.quote,row.start,row.end),
      relations:row.relations.map(item => {
        if (!["IS_A","PART_OF","MEASURES","CONTROLS","COMMUNICATES_OVER"].includes(item.type.trim()) || !item.target.trim()) throw new Error("Beziehung und Ziel sind erforderlich.");
        return {type:item.type.trim(),target:item.target.trim(),...span(text,item.quote,item.start,item.end)};
      })};
  });
}

export function spanFromSelection(text:string, utf16Start:number, utf16End:number) {
  if (!Number.isInteger(utf16Start) || !Number.isInteger(utf16End) || utf16Start < 0 || utf16Start >= utf16End || utf16End > text.length) throw new Error("Bitte eine Fundstelle im Quelltext auswählen.");
  const start=Array.from(text.slice(0,utf16Start)).length, end=Array.from(text.slice(0,utf16End)).length;
  const quote=text.slice(utf16Start,utf16End);
  if (Array.from(text).slice(start,end).join("") !== quote) throw new Error("Die Auswahl muss vollständige Unicode-Zeichen enthalten.");
  return {quote,start:String(start),end:String(end)};
}
