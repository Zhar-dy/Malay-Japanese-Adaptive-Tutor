// Print report (Phase 3C): one case per printed page, as evidence for the evaluation.
// Built from practice replies, so the same code serves a live item and a saved run.
import { $, el } from "./common.js";
import { T } from "./strings.js";

const R = T.report;

function row(list, label, value, lang) {
  if (value === undefined || value === null || value === "") return;
  const v = el("dd", null, String(value));
  if (lang) v.lang = lang;
  list.append(el("dt", null, label), v);
}

const pct = (estimate) => (estimate?.available
  ? `${estimate.label} (${(100 * (estimate.probs?.[estimate.label] ?? 0)).toFixed(1)}%)` : null);

function turnBlock(turn) {
  const d = turn.data;
  const box = el("section", "print-turn");
  const head = d.status === "solved" ? R.solved : `Tier ${d.tier} · ${d.tier_label ?? ""} · ${d.bloom ?? ""}`;
  box.append(el("h3", null, `${R.turn} ${turn.n} (${turn.event === "help" ? R.help : R.attempt}): ${head}`));
  const list = el("dl", "print-dl");
  row(list, R.learnerText, turn.learnerText, "ja");
  row(list, R.judged, [d.verdict?.attempt_is_correct ? R.correct : R.notCorrect,
    d.verdict?.judged_by, d.verdict?.error_focus].filter(Boolean).join(" · "));
  row(list, R.message, d.message);
  if (d.sentence) {
    row(list, R.sentence, d.sentence.ja, "ja");
    row(list, R.romaji, d.sentence.romaji);
    row(list, R.meaning, d.sentence.ms);
  }
  row(list, R.learnerLevel, pct(d.level_estimate?.learner_input));
  row(list, R.tutorLevel, pct(d.level_estimate?.tutor_output));
  const guard = d.guard ?? {};
  row(list, R.guard, [guard.leak_detected ? R.leak : R.noLeak, guard.regenerated && R.regenerated,
    guard.replaced && R.replaced].filter(Boolean).join(" · "));
  row(list, R.warnings, (d.warnings ?? []).join(" · ") || R.none);
  row(list, R.generatedBy, d.generated_by);
  row(list, R.time, turn.seconds === null ? null : `${turn.seconds.toFixed(1)} s`);
  box.append(list);
  return box;
}

// c: the case; turns: [{ n, event, learnerText, seconds, data }]; meta: { label, data }
export function caseReport(c, turns, meta) {
  const page = el("article", "print-case");
  const title = el("h2", null, `Kes ${c.id.replace("case-", "")} · ${c.title}`);
  if (c.review_status === "DRAFT") title.append(" ", el("span", "draft", T.evaluate.draft));
  page.append(title, el("p", "print-meta", meta.label));

  const list = el("dl", "print-dl");
  row(list, R.category, c.error_category);
  row(list, T.evaluate.meaningMs, c.intended_meaning_ms);
  row(list, T.evaluate.meaningEn, c.intended_meaning_en);
  row(list, T.evaluate.learnerInput, c.learner_input_ja, "ja");
  row(list, T.evaluate.reference, c.accepted_answers_ja.join(" / "), "ja");
  row(list, T.evaluate.note, c.context_note);
  page.append(list);

  const first = turns[0]?.data;
  if (!first) {
    page.append(el("p", "print-missing", meta.missing ?? R.notRun));
    return page;
  }
  const retrieval = el("dl", "print-dl");
  row(retrieval, T.evaluate.query, first.retrieval?.query);
  row(retrieval, T.evaluate.grammarPoints, (first.retrieval?.grammar_points ?? []).join(" · "));
  row(retrieval, R.sources, (first.sources ?? []).map((s) =>
    `[${s.ref}] ${s.pattern || s.chunk_id} (${s.jlpt_level}, ${s.score.toFixed(3)})`).join("\n"));
  row(retrieval, R.model, `${first.model} (${(first.model_digest || "?").slice(0, 12)}) · seed ${first.seed}`);
  page.append(el("h3", null, R.retrieval), retrieval);

  for (const turn of turns) page.append(turnBlock(turn));
  return page;
}

// Replace the print area with these pages and open the print dialog.
export function printPages(pages) {
  $("print-report").replaceChildren(...pages);
  window.print();
}
