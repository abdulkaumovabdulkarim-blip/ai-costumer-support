from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_admin_key
from app.api.errors import NotFoundError
from app.db.session import get_db
from app.repositories.catalog import CatalogRepository
from app.schemas.faq import FAQCreate, FAQRead, FAQUpdate

router = APIRouter(prefix="/api/faq", tags=["FAQ"])


@router.get("", response_model=list[FAQRead])
async def list_faqs(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[FAQRead]:
    repo = CatalogRepository(session)
    items = await repo.list_faqs(search=search, category=category)
    return [FAQRead.model_validate(item) for item in items]


@router.post(
    "",
    response_model=FAQRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def create_faq(
    payload: FAQCreate,
    session: AsyncSession = Depends(get_db),
) -> FAQRead:
    repo = CatalogRepository(session)
    item = await repo.create_faq(payload)
    await session.commit()
    return FAQRead.model_validate(item)


@router.put(
    "/{faq_id}",
    response_model=FAQRead,
    dependencies=[Depends(verify_admin_key)],
)
async def update_faq(
    faq_id: int,
    payload: FAQUpdate,
    session: AsyncSession = Depends(get_db),
) -> FAQRead:
    repo = CatalogRepository(session)
    item = await repo.get_faq(faq_id)
    if item is None:
        raise NotFoundError(f"FAQ item {faq_id} not found")
    updated = await repo.update_faq(item, payload)
    await session.commit()
    return FAQRead.model_validate(updated)


@router.delete(
    "/{faq_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_admin_key)],
)
async def delete_faq(
    faq_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    repo = CatalogRepository(session)
    item = await repo.get_faq(faq_id)
    if item is None:
        raise NotFoundError(f"FAQ item {faq_id} not found")
    await repo.delete_faq(item)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
