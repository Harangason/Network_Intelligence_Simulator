import type { ResultsReview } from "./workflow-api";
export function resultsReviewSummary(review:ResultsReview) {
  return {
    total:review.questions.length,
    confirmed:review.questions.filter(q => q.freshness === "CURRENT" && review.answers[q.id]?.answer === "CONFIRMED").length,
    stale:review.questions.filter(q => q.freshness === "STALE").length,
    unknown:review.questions.filter(q => q.freshness === "UNKNOWN" || !review.answers[q.id] || review.answers[q.id].answer === "UNKNOWN").length,
  };
}
