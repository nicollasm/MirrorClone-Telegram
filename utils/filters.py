"""
MirrorClone Telegram - Filtros de Mídia
========================================
Funções para determinar se uma mensagem contém mídia
elegível para clonagem (foto, vídeo, álbum).
IGNORA completamente mensagens de texto puro.
"""

import logging
from typing import Optional, List, Dict

from telethon.tl.types import (
    Message,
    MessageMediaPhoto,
    MessageMediaDocument,
    MessageMediaWebPage,
    DocumentAttributeVideo,
    DocumentAttributeAnimated,
)

from config.settings import ACCEPTED_MEDIA_MIMETYPES

logger = logging.getLogger(__name__)


def is_eligible_media(message: Message) -> bool:
    """
    Verifica se uma mensagem contém mídia elegível para clonagem.
    
    Elegível:
    - Foto (MessageMediaPhoto)
    - Vídeo (Document com atributo de vídeo ou mime_type de vídeo)
    - GIF animado (Document com atributo AnimatedAttribute)
    
    NÃO elegível:
    - Texto puro (sem media)
    - Documentos genéricos (PDF, ZIP, etc.)
    - Áudio/música
    - Links (WebPage)
    - Stickers
    """
    if not message or not message.media:
        return False

    media = message.media

    # Foto — sempre elegível
    if isinstance(media, MessageMediaPhoto):
        return True

    # Document — verifica se é vídeo ou GIF
    if isinstance(media, MessageMediaDocument):
        doc = media.document
        if not doc:
            return False

        # Verifica pelo mime_type
        mime = getattr(doc, "mime_type", "") or ""
        if mime in ACCEPTED_MEDIA_MIMETYPES:
            return True

        # Verifica pelos atributos do documento
        for attr in getattr(doc, "attributes", []):
            if isinstance(attr, (DocumentAttributeVideo, DocumentAttributeAnimated)):
                return True

    return False


def get_caption(message: Message) -> Optional[str]:
    """
    Extrai a legenda (caption) de uma mensagem de mídia.
    Retorna None se não houver legenda.
    """
    if not message:
        return None

    # A legenda pode estar em message.message ou message.text
    caption = message.message or ""
    return caption if caption.strip() else None


def get_media_type(message: Message) -> str:
    """
    Retorna o tipo de mídia em formato legível para logs.
    """
    if not message or not message.media:
        return "texto"

    media = message.media
    if isinstance(media, MessageMediaPhoto):
        return "foto"

    if isinstance(media, MessageMediaDocument):
        doc = media.document
        if not doc:
            return "document_desconhecido"

        mime = getattr(doc, "mime_type", "") or ""

        for attr in getattr(doc, "attributes", []):
            if isinstance(attr, DocumentAttributeAnimated):
                return "gif"
            if isinstance(attr, DocumentAttributeVideo):
                return "vídeo"

        if "video" in mime:
            return "vídeo"

        return f"document ({mime})"

    return type(message.media).__name__


def group_messages_by_album(
    messages: List[Message]
) -> List[List[Message]]:
    """
    Agrupa mensagens que fazem parte do mesmo álbum (grouped_id).
    Mensagens sem grouped_id ficam em grupos de 1 elemento.
    
    Retorna uma lista de grupos, onde cada grupo é uma lista de mensagens.
    """
    groups: Dict[int, List[Message]] = {}
    singles: List[List[Message]] = []

    for msg in messages:
        if msg.grouped_id:
            if msg.grouped_id not in groups:
                groups[msg.grouped_id] = []
            groups[msg.grouped_id].append(msg)
        else:
            singles.append([msg])

    # Combina álbuns e mensagens individuais
    result = list(groups.values()) + singles

    # Ordena os grupos pelo ID da primeira mensagem
    result.sort(key=lambda g: g[0].id if g else 0)

    return result
