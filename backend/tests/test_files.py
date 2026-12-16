"""Загрузка изображений и документов (ТЗ, 6.9, 6.10, задача 2.14)."""

import io
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import SquadApplication
from app.models.enums import ApplicationStatus, ApplicationType, UserRole
from app.services import files
from tests.factories import make_player, make_season, make_team, make_user


def image_bytes(fmt: str = "PNG", size: tuple[int, int] = (8, 8)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Перенаправляет media и private в tmp_path на время теста."""
    media, private = tmp_path / "media", tmp_path / "private"
    monkeypatch.setattr(settings, "media_dir", media)
    monkeypatch.setattr(settings, "private_dir", private)
    return media, private


async def make_new_player_application(
    session: AsyncSession, team, season
) -> SquadApplication:
    application = SquadApplication(
        type=ApplicationType.NEW_PLAYER,
        season_id=season.id,
        team_id=team.id,
        new_last_name="Новый",
        new_first_name="Игрок",
        status=ApplicationStatus.PENDING,
    )
    session.add(application)
    await session.flush()
    return application


async def test_set_team_logo_saves_image(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    media, _ = storage
    team = await make_team(session)

    result = await files.set_team_logo(session, team.id, io.BytesIO(image_bytes("PNG")))

    assert result.old_path is None
    assert result.url == team.logo_url
    assert team.logo_url.startswith("/media/teams/")
    saved = media / result.relative_path
    assert saved.is_file() and saved.suffix == ".png"


async def test_replacing_logo_returns_old_path(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    media, _ = storage
    team = await make_team(session)
    first = await files.set_team_logo(session, team.id, io.BytesIO(image_bytes("PNG")))
    second = await files.set_team_logo(session, team.id, io.BytesIO(image_bytes("JPEG")))

    assert second.old_path == first.relative_path
    old_file = media / first.relative_path
    # старый файл ещё на месте: его удаляет вызывающий код после успешного commit
    assert old_file.is_file()
    files.delete_media(second.old_path)
    assert not old_file.exists()
    assert (media / second.relative_path).is_file()


async def test_image_type_checked_by_content(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    team = await make_team(session)
    with pytest.raises(AppError) as not_image:
        await files.set_team_logo(session, team.id, io.BytesIO(b"this is not an image"))
    assert not_image.value.code == "INVALID_IMAGE"

    with pytest.raises(AppError) as unsupported:
        await files.set_team_logo(session, team.id, io.BytesIO(image_bytes("GIF")))
    assert unsupported.value.code == "INVALID_IMAGE"


async def test_image_size_limit(
    session: AsyncSession, storage: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "image_max_bytes", 50)
    team = await make_team(session)
    with pytest.raises(AppError) as exc:
        await files.set_team_logo(session, team.id, io.BytesIO(image_bytes("PNG")))
    assert exc.value.code == "FILE_TOO_LARGE"


async def test_team_photo_webp_and_delete(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    team = await make_team(session)
    result = await files.set_team_photo(session, team.id, io.BytesIO(image_bytes("WEBP")))
    assert result.relative_path.endswith(".webp")
    assert team.photo_url.startswith("/media/teams/")

    old = await files.delete_team_photo(session, team.id)
    assert old == result.relative_path
    assert team.photo_url is None
    # повторное удаление ничего не возвращает
    assert await files.delete_team_photo(session, team.id) is None


async def test_set_player_photo(session: AsyncSession, storage: tuple[Path, Path]) -> None:
    player = await make_player(session)
    result = await files.set_player_photo(session, player.id, io.BytesIO(image_bytes("PNG")))
    assert player.photo_url == result.url
    assert player.photo_url.startswith("/media/players/")

    with pytest.raises(NotFoundError):
        await files.set_player_photo(session, 999_999, io.BytesIO(image_bytes("PNG")))


async def test_set_application_photo_only_for_new_player(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)

    result = await files.set_application_photo(
        session, application.id, io.BytesIO(image_bytes("PNG"))
    )
    assert application.new_photo_url == result.url
    assert application.new_photo_url.startswith("/media/players/")

    player = await make_player(session)
    returning = SquadApplication(
        type=ApplicationType.RETURN,
        season_id=season.id,
        team_id=team.id,
        player_id=player.id,
        status=ApplicationStatus.PENDING,
    )
    session.add(returning)
    await session.flush()
    with pytest.raises(AppError) as exc:
        await files.set_application_photo(
            session, returning.id, io.BytesIO(image_bytes("PNG"))
        )
    assert exc.value.code == "NOT_A_NEW_PLAYER_APPLICATION"


async def test_set_application_photo_rejected_after_decision(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    """Фото заявки меняется, только пока заявка не рассмотрена (задача 4.2)."""
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)
    application.status = ApplicationStatus.REJECTED
    await session.flush()

    with pytest.raises(ConflictError) as exc:
        await files.set_application_photo(
            session, application.id, io.BytesIO(image_bytes("PNG"))
        )
    assert exc.value.code == "APPLICATION_ALREADY_DECIDED"


async def test_remove_application_photo(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    """Снятие фото при отмене или отклонении: путь возвращается для удаления после commit (4.2)."""
    media, _ = storage
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)
    stored = await files.set_application_photo(
        session, application.id, io.BytesIO(image_bytes("PNG"))
    )
    assert (media / stored.relative_path).is_file()

    relative_path = await files.remove_application_photo(session, application)

    assert relative_path == stored.relative_path
    assert application.new_photo_url is None
    # файл ещё на месте: его удаляет вызывающий код после успешного commit
    assert (media / stored.relative_path).is_file()
    files.delete_media(relative_path)
    assert not (media / stored.relative_path).exists()
    # без фото повторный вызов ничего не возвращает
    assert await files.remove_application_photo(session, application) is None


async def test_add_pdf_document(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    _, private = storage
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)
    payload = b"%PDF-1.4 test content"

    document = await files.add_application_document(
        session, application.id, filename="passport.pdf", stream=io.BytesIO(payload)
    )

    assert document.mime_type == "application/pdf"
    assert document.file_path.startswith(f"applications/{application.id}/")
    assert document.file_path.endswith(".pdf")
    assert document.original_name == "passport.pdf"
    assert document.size == len(payload)
    assert (private / document.file_path).is_file()


async def test_document_type_checked_by_content(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)

    # JPEG под именем .pdf определяется по содержимому как JPEG
    document = await files.add_application_document(
        session, application.id, filename="scan.pdf", stream=io.BytesIO(image_bytes("JPEG"))
    )
    assert document.mime_type == "image/jpeg"
    assert document.file_path.endswith(".jpg")

    with pytest.raises(AppError) as exc:
        await files.add_application_document(
            session, application.id, filename="resume.pdf", stream=io.BytesIO(b"just text")
        )
    assert exc.value.code == "INVALID_FILE_TYPE"


async def test_document_size_limit(
    session: AsyncSession, storage: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "document_max_bytes", 4)
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)
    with pytest.raises(AppError) as exc:
        await files.add_application_document(
            session,
            application.id,
            filename="big.pdf",
            stream=io.BytesIO(b"%PDF-1.4 way too long"),
        )
    assert exc.value.code == "FILE_TOO_LARGE"


async def test_document_limit_per_application(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)
    for index in range(settings.max_application_documents):
        await files.add_application_document(
            session, application.id, filename=f"{index}.pdf", stream=io.BytesIO(b"%PDF-1.4")
        )
    assert len(await files.list_application_documents(session, application.id)) == 5
    with pytest.raises(AppError) as exc:
        await files.add_application_document(
            session, application.id, filename="sixth.pdf", stream=io.BytesIO(b"%PDF-1.4")
        )
    assert exc.value.code == "DOCUMENT_LIMIT"


async def test_document_download_permissions(
    session: AsyncSession, storage: tuple[Path, Path]
) -> None:
    _, private = storage
    season = await make_season(session)
    team = await make_team(session)
    application = await make_new_player_application(session, team, season)
    document = await files.add_application_document(
        session, application.id, filename="passport.pdf", stream=io.BytesIO(b"%PDF-1.4")
    )

    admin = await make_user(session, role=UserRole.ADMIN)
    captain = await make_user(session, role=UserRole.CAPTAIN, team=team)
    stranger = await make_user(
        session, role=UserRole.CAPTAIN, team=await make_team(session)
    )

    for user in (admin, captain):
        download = await files.get_document_for_download(session, document.id, user)
        assert download.document.id == document.id
        assert download.path == private / document.file_path

    with pytest.raises(PermissionDeniedError):
        await files.get_document_for_download(session, document.id, stranger)

    with pytest.raises(NotFoundError):
        await files.get_document_for_download(session, 999_999, admin)

