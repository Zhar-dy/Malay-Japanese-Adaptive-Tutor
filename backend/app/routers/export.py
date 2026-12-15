"""Evidence export (Phase 3C): GET /api/export/items/{item_id}.json and GET /api/export/eval.csv."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from backend.app.services import cases, evalruns, export, store

router = APIRouter(prefix="/api/export")


def attachment(filename):
    return {"Content-Disposition": f'attachment; filename="{filename}"'}


@router.get("/items/{item_id}.json")
def export_item(item_id: str, request: Request):
    """Everything about one item: the case, sources, retrieval, and every turn with its prompt
    and raw model output."""
    state = request.app.state
    item = store.get_item(state.settings.app_db_path, item_id)
    if item is None:
        raise HTTPException(404, f"Unknown item_id: {item_id}")
    case = cases.get_case(state.cases, item["case_id"]) if item["case_id"] else None
    name = f"{item['case_id'] or 'item'}_{item_id[:8]}.json"
    return JSONResponse({"case": case, "item": item}, headers=attachment(name))


@router.get("/eval.csv")
def export_csv(request: Request, run_id: Optional[str] = None):
    """One row per case × turn. With run_id: the items of that saved run. Without: the newest
    item of each case in the log (the live lecturer session)."""
    state = request.app.state
    db_path = state.settings.app_db_path
    rows = []
    if run_id:
        run = evalruns.load_run(evalruns.runs_dir(state.settings), run_id)
        if run is None:
            raise HTTPException(404, f"Unknown run: {run_id}")
        saved = {c["case_id"]: c for c in run["cases"]}
        for case_id in run.get("case_ids") or list(saved):
            case = cases.get_case(state.cases, case_id) or {"id": case_id}
            entry = saved.get(case_id)
            item = store.get_item(db_path, entry["item_id"]) if entry and entry.get("item_id") else None
            if item is None:
                if entry and entry.get("item_id"):
                    note = "item not found in the log"
                else:
                    note = (entry or {}).get("error") or "not run"
                rows.append(export.missing_row(case, run_id, note))
                continue
            seconds = [t["seconds"] for t in entry["turns"]]
            rows += export.case_rows(item, case, run_id, seconds)
        name = f"eval_{run_id}.csv"
    else:
        latest = store.latest_case_items(db_path)
        for case in state.cases:
            item = store.get_item(db_path, latest[case["id"]]) if case["id"] in latest else None
            if item is None:
                rows.append(export.missing_row(case, "live", "not run yet"))
                continue
            rows += export.case_rows(item, case, "live")
        name = "eval_live.csv"
    return Response(export.to_csv(rows), media_type="text/csv; charset=utf-8", headers=attachment(name))
