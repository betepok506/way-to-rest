# FEAT-015: админка коэффициентов, категорий и титулов.

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.application.dtos import (
    CreateParticipantCategoryCommand,
    CreateRatingTitleCommand,
    CreateSportFieldCommand,
    ParticipantCategoryDTO,
    RatingTitleDTO,
    SportRatingFieldDTO,
    UpdateParticipantCategoryCommand,
    UpdateRatingTitleCommand,
    UpdateSportFieldCommand,
)
from app.domain.entities import RatingSport, WorkoutKind
from app.presentation.api.dependencies import (
    AdminPrincipalDep,
    CreateParticipantCategoryUseCaseDep,
    CreateRatingTitleUseCaseDep,
    CreateSportFieldUseCaseDep,
    DeleteParticipantCategoryUseCaseDep,
    DeleteRatingTitleUseCaseDep,
    DeleteSportFieldUseCaseDep,
    GetAdminOverviewUseCaseDep,
    ListParticipantCategoriesUseCaseDep,
    ListRatingTitlesUseCaseDep,
    ListSportFieldsUseCaseDep,
    UpdateParticipantCategoryUseCaseDep,
    UpdateRatingTitleUseCaseDep,
    UpdateSportFieldUseCaseDep,
)
from app.presentation.schemas.admin import (
    AdminOverviewResponse,
    ParticipantCategoryCreateRequest,
    ParticipantCategoryPageResponse,
    ParticipantCategoryResponse,
    ParticipantCategoryUpdateRequest,
    RatingTitleCreateRequest,
    RatingTitlePageResponse,
    RatingTitleResponse,
    RatingTitleUpdateRequest,
    SportFieldCreateRequest,
    SportFieldPageResponse,
    SportFieldResponse,
    SportFieldUpdateRequest,
)
from app.presentation.schemas.user import MessageResponse

router = APIRouter(prefix="/api/v2/admin", tags=["admin"])


def _sport_field_response(field: SportRatingFieldDTO) -> SportFieldResponse:
    return SportFieldResponse(
        id=field.id,
        sport=field.sport,
        metric=field.metric,
        coefficient=float(field.coefficient),
        created_at=field.created_at,
        updated_at=field.updated_at,
    )


def _category_response(
    category: ParticipantCategoryDTO,
) -> ParticipantCategoryResponse:
    return ParticipantCategoryResponse(
        id=category.id,
        code=category.code,
        name=category.name,
        coefficient=float(category.coefficient),
        sort_order=category.sort_order,
        created_at=category.created_at,
        updated_at=category.updated_at,
    )


def _title_response(title: RatingTitleDTO) -> RatingTitleResponse:
    return RatingTitleResponse(
        id=title.id,
        sport=title.sport,
        title=title.title,
        color=title.color,
        min_points=title.min_points,
        created_at=title.created_at,
        updated_at=title.updated_at,
    )


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    summary="Общее количество зарегистрированных пользователей",
)
async def get_admin_overview(
    _admin: AdminPrincipalDep,
    use_case: GetAdminOverviewUseCaseDep,
) -> AdminOverviewResponse:
    overview = await use_case.execute()
    return AdminOverviewResponse(
        users_count=overview.users_count,
        active_users_count=overview.active_users_count,
    )


@router.get(
    "/sport-fields",
    response_model=SportFieldPageResponse,
    summary="Поля коэффициентов вида",
)
async def list_sport_fields(
    _admin: AdminPrincipalDep,
    use_case: ListSportFieldsUseCaseDep,
    sport: Annotated[WorkoutKind, Query()],
) -> SportFieldPageResponse:
    fields = await use_case.execute(sport)
    return SportFieldPageResponse(
        items=[_sport_field_response(field) for field in fields],
        next_cursor=None,
        has_more=False,
    )


@router.post(
    "/sport-fields",
    response_model=SportFieldResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Добавить поле коэффициента вида",
)
async def create_sport_field(
    _admin: AdminPrincipalDep,
    body: SportFieldCreateRequest,
    use_case: CreateSportFieldUseCaseDep,
) -> SportFieldResponse:
    field = await use_case.execute(
        CreateSportFieldCommand(
            sport=body.sport,
            metric=body.metric,
            coefficient=Decimal(str(body.coefficient)),
        )
    )
    return _sport_field_response(field)


@router.patch(
    "/sport-fields/{field_id}",
    response_model=SportFieldResponse,
    summary="Изменить коэффициент поля вида",
)
async def update_sport_field(
    _admin: AdminPrincipalDep,
    field_id: UUID,
    body: SportFieldUpdateRequest,
    use_case: UpdateSportFieldUseCaseDep,
) -> SportFieldResponse:
    field = await use_case.execute(
        UpdateSportFieldCommand(
            field_id=field_id,
            coefficient=Decimal(str(body.coefficient)),
        )
    )
    return _sport_field_response(field)


@router.delete(
    "/sport-fields/{field_id}",
    response_model=MessageResponse,
    summary="Удалить поле коэффициента вида",
)
async def delete_sport_field(
    _admin: AdminPrincipalDep,
    field_id: UUID,
    use_case: DeleteSportFieldUseCaseDep,
) -> MessageResponse:
    await use_case.execute(field_id)
    return MessageResponse(message="Поле коэффициента удалено")


@router.get(
    "/categories",
    response_model=ParticipantCategoryPageResponse,
    summary="Категории участников",
)
async def list_categories(
    _admin: AdminPrincipalDep,
    use_case: ListParticipantCategoriesUseCaseDep,
) -> ParticipantCategoryPageResponse:
    categories = await use_case.execute()
    return ParticipantCategoryPageResponse(
        items=[_category_response(item) for item in categories],
        next_cursor=None,
        has_more=False,
    )


@router.post(
    "/categories",
    response_model=ParticipantCategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать категорию участника",
)
async def create_category(
    _admin: AdminPrincipalDep,
    body: ParticipantCategoryCreateRequest,
    use_case: CreateParticipantCategoryUseCaseDep,
) -> ParticipantCategoryResponse:
    category = await use_case.execute(
        CreateParticipantCategoryCommand(
            code=body.code,
            name=body.name,
            coefficient=Decimal(str(body.coefficient)),
        )
    )
    return _category_response(category)


@router.patch(
    "/categories/{category_id}",
    response_model=ParticipantCategoryResponse,
    summary="Изменить категорию участника",
)
async def update_category(
    _admin: AdminPrincipalDep,
    category_id: UUID,
    body: ParticipantCategoryUpdateRequest,
    use_case: UpdateParticipantCategoryUseCaseDep,
) -> ParticipantCategoryResponse:
    category = await use_case.execute(
        UpdateParticipantCategoryCommand(
            category_id=category_id,
            name=body.name,
            coefficient=(Decimal(str(body.coefficient)) if body.coefficient is not None else None),
        )
    )
    return _category_response(category)


@router.delete(
    "/categories/{category_id}",
    response_model=MessageResponse,
    summary="Удалить неиспользуемую категорию",
)
async def delete_category(
    _admin: AdminPrincipalDep,
    category_id: UUID,
    use_case: DeleteParticipantCategoryUseCaseDep,
) -> MessageResponse:
    await use_case.execute(category_id)
    return MessageResponse(message="Категория удалена")


@router.get(
    "/rating-titles",
    response_model=RatingTitlePageResponse,
    summary="Титулы вида или общего рейтинга",
)
async def list_rating_titles(
    _admin: AdminPrincipalDep,
    use_case: ListRatingTitlesUseCaseDep,
    sport: Annotated[RatingSport, Query()],
) -> RatingTitlePageResponse:
    titles = await use_case.execute(sport)
    return RatingTitlePageResponse(
        items=[_title_response(item) for item in titles],
        next_cursor=None,
        has_more=False,
    )


@router.post(
    "/rating-titles",
    response_model=RatingTitleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать титул",
)
async def create_rating_title(
    _admin: AdminPrincipalDep,
    body: RatingTitleCreateRequest,
    use_case: CreateRatingTitleUseCaseDep,
) -> RatingTitleResponse:
    title = await use_case.execute(
        CreateRatingTitleCommand(
            sport=body.sport,
            title=body.title,
            color=body.color,
            min_points=body.min_points,
        )
    )
    return _title_response(title)


@router.patch(
    "/rating-titles/{title_id}",
    response_model=RatingTitleResponse,
    summary="Изменить титул",
)
async def update_rating_title(
    _admin: AdminPrincipalDep,
    title_id: UUID,
    body: RatingTitleUpdateRequest,
    use_case: UpdateRatingTitleUseCaseDep,
) -> RatingTitleResponse:
    title = await use_case.execute(
        UpdateRatingTitleCommand(
            title_id=title_id,
            title=body.title,
            color=body.color,
            min_points=body.min_points,
        )
    )
    return _title_response(title)


@router.delete(
    "/rating-titles/{title_id}",
    response_model=MessageResponse,
    summary="Удалить титул",
)
async def delete_rating_title(
    _admin: AdminPrincipalDep,
    title_id: UUID,
    use_case: DeleteRatingTitleUseCaseDep,
) -> MessageResponse:
    await use_case.execute(title_id)
    return MessageResponse(message="Титул удалён")
