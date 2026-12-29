# FEAT-015: публичные рейтинги — таблица лидеров, метаданные, профиль.

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.application.dtos import RankingFilters, RatingTitleRefDTO
from app.domain.entities import WorkoutKind
from app.presentation.api.dependencies import (
    GetRankingMetaUseCaseDep,
    GetRankingProfileUseCaseDep,
    ListRankingLeaderboardUseCaseDep,
)
from app.presentation.schemas.rankings import (
    RankingAchievementResponse,
    RankingCategoryResponse,
    RankingHistoryPointResponse,
    RankingLeaderboardPageResponse,
    RankingLeaderboardParams,
    RankingMetaResponse,
    RankingRowResponse,
    RankingTitleResponse,
    UserRankingResponse,
)

router = APIRouter(prefix="/api/v2/rankings", tags=["rankings"])


def _title_response(title: RatingTitleRefDTO | None) -> RankingTitleResponse | None:
    if title is None:
        return None
    return RankingTitleResponse(name=title.name, color=title.color)


@router.get(
    "/leaderboard",
    response_model=RankingLeaderboardPageResponse,
    summary="Таблица лидеров по баллам",
)
async def list_leaderboard(
    params: Annotated[RankingLeaderboardParams, Query()],
    use_case: ListRankingLeaderboardUseCaseDep,
) -> RankingLeaderboardPageResponse:
    page = await use_case.execute(
        RankingFilters(
            kind=params.kind,
            category=params.category,
            city=params.city,
            q=params.q,
        ),
        cursor=params.cursor,
        limit=params.limit,
    )
    return RankingLeaderboardPageResponse(
        items=[
            RankingRowResponse(
                user_id=item.user_id,
                username=item.username,
                full_name=item.full_name,
                city=item.city,
                category=(
                    RankingCategoryResponse(
                        code=item.category.code,
                        name=item.category.name,
                    )
                    if item.category is not None
                    else None
                ),
                rating=item.rating,
                position=item.position,
                title=(
                    RankingTitleResponse(
                        name=item.title.name,
                        color=item.title.color,
                    )
                    if item.title is not None
                    else None
                ),
            )
            for item in page.items
        ],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
        window_days=page.window_days,
    )


@router.get(
    "/meta",
    response_model=RankingMetaResponse,
    summary="Справочники фильтров рейтинга",
)
async def get_ranking_meta(
    use_case: GetRankingMetaUseCaseDep,
) -> RankingMetaResponse:
    meta = await use_case.execute()
    return RankingMetaResponse(
        categories=[
            RankingCategoryResponse(code=item.code, name=item.name) for item in meta.categories
        ],
        cities=meta.cities,
        window_days=meta.window_days,
        history_days=meta.history_days,
    )


@router.get(
    "/users/{username}",
    response_model=UserRankingResponse,
    summary="Рейтинг, история и достижения пользователя",
)
async def get_user_ranking(
    username: Annotated[str, Path(min_length=3, max_length=150)],
    use_case: GetRankingProfileUseCaseDep,
    kind: Annotated[WorkoutKind | None, Query()] = None,
) -> UserRankingResponse:
    result = await use_case.execute(username, kind)
    return UserRankingResponse(
        username=result.username,
        kind=result.kind,
        rating=result.rating,
        position=result.position,
        title=(
            RankingTitleResponse(
                name=result.title.name,
                color=result.title.color,
            )
            if result.title is not None
            else None
        ),
        window_days=result.window_days,
        history_days=result.history_days,
        history=[
            RankingHistoryPointResponse(date=point.date, rating=point.rating)
            for point in result.history
        ],
        achievements=[
            RankingAchievementResponse(
                code=item.achievement.code,
                title=item.achievement.title,
                description=item.achievement.description,
                color=item.achievement.color,
                unlocked=item.unlocked,
                progress=item.progress,
                target=float(item.achievement.threshold),
            )
            for item in result.achievements
        ],
    )
