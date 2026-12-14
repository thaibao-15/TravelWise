from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.api.deps import get_session, require_admin
from app.models.knowledge import Knowledge
from app.models.place import Place
from app.models.place_image import PlaceImage
from app.models.user import User
from app.schemas.knowledge import KnowledgeCreate, KnowledgeResponse
from app.schemas.place import (
    NearbyPlaceResponse,
    PlaceCreate,
    PlaceDetailResponse,
    PlaceImageCreate,
    PlaceImageResponse,
    PlaceResponse,
)
from app.services.knowledge_service import KnowledgeService
from app.services.place_service import PlaceService

router = APIRouter(
    prefix="/api/v1/places",
    tags=["Places"],
)


@router.get("/", response_model=List[PlaceResponse])
def list_places(
    category_id: Optional[int] = Query(default=None, description="Lọc theo category"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> List[Place]:
    """Lấy danh sách places. Hỗ trợ filter theo category_id và phân trang. Public."""
    return PlaceService.list_places(session, category_id=category_id, skip=skip, limit=limit)


@router.get("/search", response_model=List[PlaceResponse])
def search_places(
    q: str = Query(..., min_length=1, description="Từ khóa tìm kiếm địa điểm"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> List[Place]:
    """Tìm kiếm theo tên, mô tả, địa chỉ hoặc tên category. Public."""
    return PlaceService.search_places_by_keyword(session, query=q, skip=skip, limit=limit)


@router.get("/nearby", response_model=List[NearbyPlaceResponse])
def get_nearby_places(
    latitude: float = Query(..., ge=-90, le=90, description="Vĩ độ vị trí hiện tại"),
    longitude: float = Query(..., ge=-180, le=180, description="Kinh độ vị trí hiện tại"),
    radius_km: float = Query(default=10, gt=0, le=500, description="Bán kính tìm kiếm (km)"),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
) -> List[NearbyPlaceResponse]:
    """Lấy các địa điểm có tọa độ gần vị trí hiện tại, xếp theo khoảng cách."""
    places_with_distance = PlaceService.get_nearby_places(
        session,
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        limit=limit,
    )
    return [
        NearbyPlaceResponse(
            **PlaceResponse.model_validate(place).model_dump(),
            distance_km=round(distance_km, 2),
        )
        for place, distance_km in places_with_distance
    ]


@router.get("/category/{category_id}", response_model=List[PlaceResponse])
def get_places_by_category(
    category_id: int,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> List[Place]:
    """Lấy danh sách địa điểm theo category ID. Hỗ trợ phân trang. Public."""
    return PlaceService.get_places_by_category(
        session, category_id=category_id, skip=skip, limit=limit
    )


@router.get("/{place_id}", response_model=PlaceDetailResponse)
def get_place(
    place_id: int,
    session: Session = Depends(get_session),
) -> Place:
    """Lấy chi tiết place theo ID (bao gồm restaurant/hotel detail, images). Public."""
    return PlaceService.get_place_by_id(session, place_id)


@router.post("/", response_model=PlaceResponse, status_code=status.HTTP_201_CREATED)
def create_place(
    data: PlaceCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_admin),
) -> Place:
    """Tạo place mới. Chỉ dành cho ADMIN."""
    return PlaceService.create_place(session, data)


@router.get("/{place_id}/knowledge", response_model=List[KnowledgeResponse])
def get_place_knowledge(
    place_id: int,
    session: Session = Depends(get_session),
) -> List[Knowledge]:
    """Lấy danh sách knowledge articles của một place. Public."""
    return KnowledgeService.get_knowledge_by_place(session, place_id)


@router.post(
    "/{place_id}/knowledge",
    response_model=KnowledgeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_place_knowledge(
    place_id: int,
    data: KnowledgeCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_admin),
) -> Knowledge:
    """Tạo knowledge article cho một place. Chỉ dành cho ADMIN."""
    # Ensure place_id in body matches the URL param
    data.place_id = place_id
    return KnowledgeService.create_knowledge(session, data)


@router.get("/{place_id}/images", response_model=List[PlaceImageResponse])
def get_place_images(
    place_id: int,
    session: Session = Depends(get_session),
) -> List[PlaceImage]:
    """Lấy danh sách hình ảnh của một địa điểm du lịch. Public."""
    place = PlaceService.get_place_by_id(session, place_id)
    return place.images


@router.post(
    "/{place_id}/images",
    response_model=PlaceImageResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_place_image(
    place_id: int,
    data: PlaceImageCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_admin),
) -> PlaceImage:
    """Thêm hình ảnh cho một địa điểm du lịch. Chỉ dành cho ADMIN."""
    return PlaceService.add_image_to_place(session, place_id, data)


from app.schemas.place_search import PlaceSearchRequest, PlaceSearchResponse
from app.services.place_search_service import PlaceSearchService


@router.post(
    "/search-for-itinerary",
    response_model=PlaceSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Direct search places for itinerary with TripPlanningContext",
    description="Tìm kiếm và xếp hạng các địa điểm thực tế từ SQL Server dựa trên TripPlanningContext được truyền trực tiếp.",
)
def search_places_for_itinerary(
    request: PlaceSearchRequest,
    session: Session = Depends(get_session),
) -> PlaceSearchResponse:
    """Direct itinerary place search endpoint using context from request body."""
    from app.schemas.trip_planning import TripPlanningContext

    context = request.context or TripPlanningContext()
    return PlaceSearchService.search_places_for_itinerary(
        session=session,
        context=context,
        skip=request.skip,
        limit=request.limit,
    )
