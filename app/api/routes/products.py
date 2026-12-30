from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import verify_admin_key
from app.api.errors import ConflictError, NotFoundError
from app.db.session import get_db
from app.repositories.catalog import CatalogRepository
from app.schemas.product import ProductCreate, ProductRead, ProductUpdate

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=list[ProductRead])
async def list_products(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    stock_status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[ProductRead]:
    repo = CatalogRepository(session)
    products = await repo.list_products(
        search=search, category=category, stock_status=stock_status
    )
    return [ProductRead.from_orm_model(p) for p in products]


@router.get("/{product_id}", response_model=ProductRead)
async def get_product(
    product_id: int,
    session: AsyncSession = Depends(get_db),
) -> ProductRead:
    repo = CatalogRepository(session)
    product = await repo.get_product(product_id)
    if product is None:
        raise NotFoundError(f"Product {product_id} not found")
    return ProductRead.from_orm_model(product)


@router.post(
    "",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_key)],
)
async def create_product(
    payload: ProductCreate,
    session: AsyncSession = Depends(get_db),
) -> ProductRead:
    repo = CatalogRepository(session)
    existing = await repo.get_product_by_sku(payload.sku)
    if existing is not None:
        raise ConflictError(f"Product with SKU '{payload.sku}' already exists")
    product = await repo.create_product(payload)
    await session.commit()
    return ProductRead.from_orm_model(product)


@router.put(
    "/{product_id}",
    response_model=ProductRead,
    dependencies=[Depends(verify_admin_key)],
)
async def update_product(
    product_id: int,
    payload: ProductUpdate,
    session: AsyncSession = Depends(get_db),
) -> ProductRead:
    repo = CatalogRepository(session)
    product = await repo.get_product(product_id)
    if product is None:
        raise NotFoundError(f"Product {product_id} not found")
    if payload.sku and payload.sku != product.sku:
        existing = await repo.get_product_by_sku(payload.sku)
        if existing is not None:
            raise ConflictError(f"Product with SKU '{payload.sku}' already exists")
    updated = await repo.update_product(product, payload)
    await session.commit()
    return ProductRead.from_orm_model(updated)


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_admin_key)],
)
async def delete_product(
    product_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    repo = CatalogRepository(session)
    product = await repo.get_product(product_id)
    if product is None:
        raise NotFoundError(f"Product {product_id} not found")
    await repo.delete_product(product)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
