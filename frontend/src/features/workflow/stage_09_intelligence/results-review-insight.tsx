"use client";
import { useEffect, useState } from "react";
import { getResultsReview, type ResultsReview } from "@/features/workflow/lib/workflow-api";
import { resultsReviewSummary } from "@/features/workflow/lib/results-review-summary";

/** Fachliche Rückmeldungen bleiben getrennt von technischen Bewertungen. */
export function ResultsReviewInsight({projectId, knowledgeStatus}:{projectId:string; knowledgeStatus?:{status?:string; source?:string; index_generation?:string|number; error_kind?:string}}) {
  const [review, setReview] = useState<ResultsReview | null>(null);
  const [state, setState] = useState<"LOADING"|"AVAILABLE"|"UNAVAILABLE">("LOADING");
  useEffect(() => {
    let current = true; setState("LOADING"); setReview(null);
    getResultsReview(projectId).then(value => { if (current) { setReview(value.review); setState("AVAILABLE"); } })
      .catch(() => { if (current) setState("UNAVAILABLE"); });
    return () => { current = false; };
  }, [projectId]);
  if (state === "LOADING") return <section><h3>Fachliche Rückmeldungen</h3><p>Werden geladen.</p></section>;
  if (state === "UNAVAILABLE") return <section><h3>Fachliche Rückmeldungen</h3><p>Prüfung nicht verfügbar; Abdeckung unbekannt.</p></section>;
  if (!review) return <section><h3>Fachliche Rückmeldungen</h3><p>Noch keine fachliche Abschlussprüfung vorhanden.</p></section>;
  const { confirmed: current, stale, unknown } = resultsReviewSummary(review);
  return <section><h3>Fachliche Rückmeldungen</h3><p>Wissenskontext: {knowledgeStatus?.status === "UNAVAILABLE" ? "Nicht verfügbar" : knowledgeStatus?.status === "NO_MATCH" ? "Kein Treffer" : knowledgeStatus?.status === "READY" ? "Abgefragt" : knowledgeStatus?.status === "NOT_REQUESTED" ? "Nicht angefragt" : "Unbekannt"} · Quelle: {knowledgeStatus?.source ?? "Unbekannt"} · Indexgeneration: {knowledgeStatus?.index_generation ?? "Unbekannt"}</p><p>{current} von {review.questions.length} Prüfpunkten aktuell bestätigt; {stale} veraltet, {unknown} offen oder unklar. Kategorien können sich überschneiden.</p><p>Diese Abdeckung ersetzt keine technischen Prüfungen. Ob ein vorgeschlagener Erfahrungstext fachlich freigegeben und im Wissensindex verfügbar ist, wird hier nicht behauptet.</p></section>;
}
