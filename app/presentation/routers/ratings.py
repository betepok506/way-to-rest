# Роутер рейтингов пользователей.

from typing import Annotated

from fastapi import APIRouter, Query

from app.application.dtos import MyRatingDTO, RatingFilters
from app.presentation.api.dependencies import (
    GetMyRatingUseCaseDep,
    ListLeaderboardUseCaseDep,
    PrincipalDep,
)
from app.presentation.schemas.ratings import (
    LeaderboardItemResponse,
    LeaderboardPageResponse,
    LeaderboardParams,
    MyRatingResponse,
)

router = APIRouter(prefix="/api/v2/ratings", tags=["ratings"])


def _my_rating_response(rating: MyRatingDTO) -> MyRatingResponse:
    return MyRatingResponse(
        score=rating.score,
        global_position=rating.global_position,
        city_position=rating.city_position,
        region_position=rating.region_position,
        republic_position=rating.republic_position,
    )


@router.get(
    "/me",
    response_model=MyRatingResponse,
    summary="Свой рейтинг",
)
async def get_my_rating(
    principal: PrincipalDep,
    use_case: GetMyRatingUseCaseDep,
) -> MyRatingResponse:
    return _my_rating_response(await use_case.execute(principal.user_id))


@router.get(
    "/leaderboard",
    response_model=LeaderboardPageResponse,
    summary="Рейтинг лидеров",
)
async def list_leaderboard(
    params: Annotated[LeaderboardParams, Query()],
    use_case: ListLeaderboardUseCaseDep,
) -> LeaderboardPageResponse:
    page = await use_case.execute(
        RatingFilters(
            scope=params.scope,
            country=params.country,
            region=params.region,
            republic=params.republic,
            city=params.city,
            community_id=params.community_id,
        ),
        cursor=params.cursor,
        limit=params.limit,
    )
    return LeaderboardPageResponse(
        items=[
            LeaderboardItemResponse(
                user_id=item.user_id,
                username=item.username,
                score=item.score,
                position=item.position,
            )
            for item in page.items
        ],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )
