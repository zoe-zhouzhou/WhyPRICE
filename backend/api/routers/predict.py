"""Similar trading days endpoint."""

from fastapi import APIRouter, HTTPException, Query

router = APIRouter()


@router.get("/{symbol}/similar-days")
def get_similar_days(
    symbol: str,
    date: str = Query(...),
    top_k: int = Query(10, ge=1, le=30),
):
    """Find historically similar trading days based on news sentiment + price features."""
    from backend.ml.similar import find_similar_days

    result = find_similar_days(symbol.upper(), date, top_k)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result
