import type { KnowledgeEvidence } from "./workflow-api";
export const relationshipLabels:Record<string,string> = {IS_A:"ist eine Art von", PART_OF:"ist Teil von", MEASURES:"misst", CONTROLS:"steuert", COMMUNICATES_OVER:"kommuniziert über"};
export function evidenceRows(value:KnowledgeEvidence | undefined, source?:string, reviewStatus?:string):Array<{label:string;value:string}> {
  const evidence=value ?? {};
  const text=(x:unknown) => typeof x === "string" && x.trim() ? x : undefined;
  const position=(x:unknown) => typeof x === "number" && Number.isInteger(x) && x >= 0 ? String(x) : undefined;
  const start=position(evidence.source_start), end=position(evidence.source_end);
  const retrieval=text(source);
  const origin=text(evidence.source_uri) ?? text(evidence.uri) ?? text(evidence.source_id) ?? retrieval ?? "Unbekannt";
  return [
    {label:"Quelle",value:origin},
    ...(retrieval && retrieval !== origin ? [{label:"Trefferherkunft",value:retrieval}] : []),
    {label:"Prüfsumme",value:text(evidence.source_sha256) ?? "Nicht angegeben"},
    {label:"Revision",value:text(evidence.source_revision) ?? text(evidence.version) ?? "Unbekannt"},
    {label:"Zitat",value:text(evidence.source_quote) ?? text(evidence.quote) ?? "Nicht angegeben"},
    {label:"Fundstelle",value:start !== undefined && end !== undefined ? `${start}–${end}` : "Nicht angegeben"},
    {label:"Projektbereich",value:text(evidence.scope) ?? text(evidence.project_id) ?? "Unbekannt"},
    {label:"Prüfstatus",value:text(evidence.review_state) ?? text(evidence.approval_state) ?? text(reviewStatus) ?? "Unbekannt"},
    {label:"Prüfende Person",value:text(evidence.reviewed_by) ?? "Nicht angegeben"},
  ];
}
