"""A metric of our own for `adk eval`: does the answer cite sections that exist?"""
from google.adk.evaluation.evaluator import EvaluationResult, EvalStatus, PerInvocationResult

from askpg.db import connect

from .answers import CITATION


def cites_real_sections(eval_metric, actual_invocations, expected_invocations=None, conversation_scenario=None):
    with connect() as conn:
        real = {row[0] for row in conn.execute("SELECT DISTINCT section FROM chunks")}
    results = []
    for invocation in actual_invocations:
        parts = invocation.final_response.parts if invocation.final_response else []
        cited = set(CITATION.findall("".join(p.text or "" for p in parts)))
        score = float(bool(cited) and cited <= real)
        results.append(PerInvocationResult(
            actual_invocation=invocation, score=score,
            eval_status=EvalStatus.PASSED if score == 1.0 else EvalStatus.FAILED))
    overall = sum(r.score for r in results) / len(results)
    return EvaluationResult(overall_score=overall, per_invocation_results=results,
                            overall_eval_status=EvalStatus.PASSED if overall == 1.0 else EvalStatus.FAILED)
