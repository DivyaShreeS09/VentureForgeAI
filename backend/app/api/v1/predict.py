from fastapi import APIRouter, Depends

from app.analysis.nodes import MIN_DESCRIPTION_LENGTH
from app.api.deps import current_user
from app.ml.business_archetype import detect_business_archetype
from app.ml.positioning_taxonomy import extract_deployment_sectors
from app.ml.predictor import IndustryClassifierUnavailable, predict_industry
from app.schemas.discovery_preview import (
    CustomerHint,
    IndustryPreviewRequest,
    IndustryPreviewResponse,
)

router = APIRouter(
    prefix="/predict", tags=["predict"], dependencies=[Depends(current_user)]
)


@router.post("/industry", response_model=IndustryPreviewResponse)
def preview_industry(payload: IndustryPreviewRequest) -> IndustryPreviewResponse:
    """Preview industry."""
    description = payload.description.strip()
    if len(description) < MIN_DESCRIPTION_LENGTH:
        return IndustryPreviewResponse(available=False)

    try:
        result = predict_industry(payload.name, description)
    except IndustryClassifierUnavailable:
        return IndustryPreviewResponse(available=False)

    sectors = extract_deployment_sectors(description)
    detected_keywords = sorted(
        {keyword for sector in sectors for keyword in sector["matched_text"]}
    )
    archetype = detect_business_archetype(description)

    return IndustryPreviewResponse(
        available=True,
        predicted_industry=result["predicted_industry"],
        confidence=result["confidence"],
        is_uncertain=result["is_uncertain"],
        uncertainty_reasons=result["uncertainty_reasons"],
        secondary_industry=result["secondary_industry"],
        secondary_confidence=result["secondary_confidence"],
        model_version=result["model_version"],
        customer_hints=[CustomerHint(**sector) for sector in sectors],
        detected_keywords=detected_keywords,
        business_archetype=archetype["archetype"],
        question_track=archetype["question_track"],
        archetype_confidence=archetype["confidence"],
        archetype_label=archetype["label"],
        archetype_is_uncertain=archetype["is_uncertain"],
    )
