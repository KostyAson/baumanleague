"""Файлы: изображения команд и игроков и документы заявок (ТЗ, разделы 6.9, 6.10).

Изображения (JPG, PNG, WebP, до 5 МБ) лежат в публичной папке `media/...`, тип проверяется по
содержимому через Pillow, а не по расширению. Документы заявок (PDF, JPG, PNG, до 10 МБ, до 5 на
заявку) лежат в закрытой папке `private/applications/{id}/`, PDF проверяется по сигнатуре.

Сервисы делают flush, но не commit. При замене файла сервис возвращает путь прежнего файла, а
удаляет его вызывающий код после успешного commit (конвенция проекта). Размер проверяется по мере
чтения потока, файл целиком в память не загружается.
"""

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from secrets import token_hex
from typing import BinaryIO

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.models import ApplicationDocument, SquadApplication, Team, User
from app.models.enums import (
    UNRESOLVED_APPLICATION_STATUSES,
    ApplicationType,
    UserRole,
)
from app.services.audit import log_action
from app.services.players import get_player

MEDIA_URL_PREFIX = "/media"
CHUNK_SIZE = 64 * 1024

# Изображения (ТЗ, 6.10): формат по содержимому -> расширение файла
IMAGE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}

# Документы заявок (ТЗ, 6.9): расширение, MIME и сигнатура содержимого
DOCUMENT_SIGNATURES = (
    (".pdf", "application/pdf", b"%PDF-"),
    (".jpg", "image/jpeg", b"\xff\xd8\xff"),
    (".png", "image/png", b"\x89PNG\r\n\x1a\n"),
)


@dataclass(frozen=True)
class StoredFile:
    """Результат сохранения изображения.

    `old_path` — прежний файл (относительно MEDIA_DIR), который нужно удалить после commit.
    """

    relative_path: str  # относительно MEDIA_DIR, например teams/ab12cd.jpg
    url: str  # публичный URL, например /media/teams/ab12cd.jpg
    old_path: str | None


@dataclass(frozen=True)
class DocumentDownload:
    document: ApplicationDocument
    path: Path  # абсолютный путь к файлу


def media_url(relative_path: str) -> str:
    return f"{MEDIA_URL_PREFIX}/{relative_path}"


def media_relative_path(url: str | None) -> str | None:
    """Превращает сохранённый URL вида `/media/teams/x.jpg` в путь относительно MEDIA_DIR."""
    prefix = MEDIA_URL_PREFIX + "/"
    if not url or not url.startswith(prefix):
        return None
    return url[len(prefix):]


def delete_media(relative_path: str | None) -> None:
    """Удаляет файл из публичной папки media. Вызывается после успешного commit (ТЗ, 6.10)."""
    if not relative_path:
        return
    (settings.media_path / relative_path).unlink(missing_ok=True)


def _temp_path() -> Path:
    handle, name = tempfile.mkstemp()
    os.close(handle)
    return Path(name)


def _write_stream(stream: BinaryIO, target: Path, max_bytes: int) -> int:
    """Читает поток по частям в файл и проверяет размер по мере чтения (ТЗ, 6.9, 6.10).

    Файл целиком в память не загружается. При превышении `max_bytes` файл удаляется и бросается
    `FILE_TOO_LARGE`.
    """
    total = 0
    try:
        with target.open("wb") as out:
            while True:
                chunk = stream.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise AppError(
                        "FILE_TOO_LARGE", f"Размер файла превышает допустимый ({max_bytes} байт)"
                    )
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return total


def _save_image(stream: BinaryIO, directory: str) -> str:
    """Сохраняет изображение из потока в `media/<directory>/<random>.<ext>` (ТЗ, 6.10).

    Тип проверяется по содержимому через Pillow. Возвращает путь относительно MEDIA_DIR.
    """
    target_dir = settings.media_path / directory
    target_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = _temp_path()
    try:
        _write_stream(stream, tmp_path, settings.image_max_bytes)
        try:
            with Image.open(tmp_path) as image:
                image_format = image.format
                image.verify()
        except Exception as error:
            raise AppError(
                "INVALID_IMAGE", "Файл не является изображением JPG, PNG или WebP"
            ) from error
        if image_format not in IMAGE_EXTENSIONS:
            raise AppError("INVALID_IMAGE", "Допустимы только JPG, PNG и WebP")
        name = token_hex(16) + IMAGE_EXTENSIONS[image_format]
        shutil.move(str(tmp_path), str(target_dir / name))
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return f"{directory}/{name}"


async def _get_team(session: AsyncSession, team_id: int) -> Team:
    team = await session.get(Team, team_id)
    if team is None:
        raise NotFoundError("Команда не найдена", code="TEAM_NOT_FOUND")
    return team


async def set_team_logo(
    session: AsyncSession, team_id: int, stream: BinaryIO, *, actor_id: int | None = None
) -> StoredFile:
    """Загружает логотип команды (ТЗ, 6.10). Прежний файл возвращается для удаления после commit."""
    team = await _get_team(session, team_id)
    old_path = media_relative_path(team.logo_url)
    relative_path = _save_image(stream, "teams")
    team.logo_url = media_url(relative_path)
    await session.flush()
    await log_action(
        session, actor_id, "team.set_logo", "team", team.id, {"url": team.logo_url}
    )
    return StoredFile(relative_path, team.logo_url, old_path)


async def set_team_photo(
    session: AsyncSession, team_id: int, stream: BinaryIO, *, actor_id: int | None = None
) -> StoredFile:
    """Загружает общее фото команды (ТЗ, 6.10). Прежний файл возвращается для удаления после commit."""
    team = await _get_team(session, team_id)
    old_path = media_relative_path(team.photo_url)
    relative_path = _save_image(stream, "teams")
    team.photo_url = media_url(relative_path)
    await session.flush()
    await log_action(
        session, actor_id, "team.set_photo", "team", team.id, {"url": team.photo_url}
    )
    return StoredFile(relative_path, team.photo_url, old_path)


async def delete_team_photo(
    session: AsyncSession, team_id: int, *, actor_id: int | None = None
) -> str | None:
    """Удаляет общее фото команды (ТЗ, 6.10). Возвращает прежний путь для удаления после commit."""
    team = await _get_team(session, team_id)
    old_path = media_relative_path(team.photo_url)
    team.photo_url = None
    await session.flush()
    await log_action(session, actor_id, "team.delete_photo", "team", team.id, {})
    return old_path


async def set_player_photo(
    session: AsyncSession, player_id: int, stream: BinaryIO, *, actor_id: int | None = None
) -> StoredFile:
    """Загружает фото игрока (ТЗ, 6.10). Прежний файл возвращается для удаления после commit."""
    player = await get_player(session, player_id)
    old_path = media_relative_path(player.photo_url)
    relative_path = _save_image(stream, "players")
    player.photo_url = media_url(relative_path)
    await session.flush()
    await log_action(
        session, actor_id, "player.set_photo", "player", player.id, {"url": player.photo_url}
    )
    return StoredFile(relative_path, player.photo_url, old_path)


async def set_application_photo(
    session: AsyncSession, application_id: int, stream: BinaryIO, *, actor_id: int | None = None
) -> StoredFile:
    """Фото нового игрока в заявке `new_player` (ТЗ, 6.1, 6.10; задача 4.2).

    Файл хранится как фото игрока (`media/players/...`): при проведении заявки он используется
    для создаваемого игрока. Фото есть только у заявки `new_player`, пока она не рассмотрена
    (`NOT_A_NEW_PLAYER_APPLICATION` / `APPLICATION_ALREADY_DECIDED`). Прежний файл возвращается
    для удаления после commit.
    """
    application = await session.get(SquadApplication, application_id)
    if application is None:
        raise NotFoundError("Заявка не найдена", code="APPLICATION_NOT_FOUND")
    if application.type != ApplicationType.NEW_PLAYER:
        raise AppError(
            "NOT_A_NEW_PLAYER_APPLICATION", "Фото нового игрока есть только у заявки new_player"
        )
    if application.status not in UNRESOLVED_APPLICATION_STATUSES:
        raise ConflictError(
            "APPLICATION_ALREADY_DECIDED", "Заявка уже рассмотрена: фото изменить нельзя"
        )
    old_path = media_relative_path(application.new_photo_url)
    relative_path = _save_image(stream, "players")
    application.new_photo_url = media_url(relative_path)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "application.set_photo",
        "squad_application",
        application.id,
        {"url": application.new_photo_url},
    )
    return StoredFile(relative_path, application.new_photo_url, old_path)


async def remove_application_photo(
    session: AsyncSession, application: SquadApplication, *, actor_id: int | None = None
) -> str | None:
    """Снимает фото заявки при её отмене или отклонении (задача 4.2).

    Возвращает путь прежнего файла (относительно MEDIA_DIR): файл удаляет вызывающий код после
    успешного commit (`delete_media`), как при замене изображений. Если фото нет — `None`.
    """
    relative_path = media_relative_path(application.new_photo_url)
    if relative_path is None:
        return None
    application.new_photo_url = None
    await session.flush()
    await log_action(
        session,
        actor_id,
        "application.delete_photo",
        "squad_application",
        application.id,
        {},
    )
    return relative_path


# --- Документы заявок (ТЗ, 6.9) ---------------------------------------------------------------


def _detect_document(path: Path) -> tuple[str, str]:
    """Определяет тип документа по сигнатуре содержимого. Возвращает (расширение, MIME)."""
    with path.open("rb") as file:
        header = file.read(16)
    for extension, mime, signature in DOCUMENT_SIGNATURES:
        if header.startswith(signature):
            return extension, mime
    raise AppError("INVALID_FILE_TYPE", "Допустимы только PDF, JPG и PNG")


async def add_application_document(
    session: AsyncSession,
    application_id: int,
    *,
    filename: str,
    stream: BinaryIO,
    actor_id: int | None = None,
) -> ApplicationDocument:
    """Прикладывает документ к заявке (ТЗ, 6.9): PDF, JPG или PNG, до 10 МБ, до 5 на заявку.

    Тип проверяется по сигнатуре содержимого, размер — по мере чтения потока. Файл лежит в
    `private/applications/{id}/`, в БД путь хранится относительно PRIVATE_DIR.
    """
    application = await session.get(SquadApplication, application_id)
    if application is None:
        raise NotFoundError("Заявка не найдена", code="APPLICATION_NOT_FOUND")

    existing = await session.scalar(
        select(func.count())
        .select_from(ApplicationDocument)
        .where(ApplicationDocument.application_id == application_id)
    )
    if (existing or 0) >= settings.max_application_documents:
        raise AppError(
            "DOCUMENT_LIMIT",
            f"К заявке можно приложить не больше {settings.max_application_documents} документов",
        )

    directory = settings.private_path / "applications" / str(application_id)
    directory.mkdir(parents=True, exist_ok=True)
    tmp_path = _temp_path()
    try:
        size = _write_stream(stream, tmp_path, settings.document_max_bytes)
        extension, mime_type = _detect_document(tmp_path)
        name = token_hex(16) + extension
        shutil.move(str(tmp_path), str(directory / name))
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    document = ApplicationDocument(
        application_id=application_id,
        file_path=f"applications/{application_id}/{name}",
        original_name=filename[:300],
        mime_type=mime_type,
        size=size,
    )
    session.add(document)
    await session.flush()
    await log_action(
        session,
        actor_id,
        "application.add_document",
        "squad_application",
        application_id,
        {"document_id": document.id, "name": filename, "size": size},
    )
    return document


async def list_application_documents(
    session: AsyncSession, application_id: int
) -> list[ApplicationDocument]:
    """Документы заявки (ТЗ, 6.9)."""
    return list(
        await session.scalars(
            select(ApplicationDocument)
            .where(ApplicationDocument.application_id == application_id)
            .order_by(ApplicationDocument.id)
        )
    )


async def get_document_for_download(
    session: AsyncSession, document_id: int, user: User
) -> DocumentDownload:
    """Документ для скачивания: только админ или команда, подавшая заявку (ТЗ, 6.9)."""
    document = await session.get(ApplicationDocument, document_id)
    if document is None:
        raise NotFoundError("Документ не найден", code="DOCUMENT_NOT_FOUND")
    application = await session.get(SquadApplication, document.application_id)
    allowed = user.role == UserRole.ADMIN or (
        user.role == UserRole.CAPTAIN
        and user.team_id is not None
        and application is not None
        and application.team_id == user.team_id
    )
    if not allowed:
        raise PermissionDeniedError("Документ доступен только админу и подавшей команде")
    path = settings.private_path / document.file_path
    if not path.is_file():
        raise NotFoundError("Файл документа не найден", code="DOCUMENT_FILE_NOT_FOUND")
    return DocumentDownload(document, path)

