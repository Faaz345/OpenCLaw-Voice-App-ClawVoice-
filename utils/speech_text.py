from __future__ import annotations

import re
import unicodedata


_CODE_BLOCK_RE = re.compile(r'```[\s\S]*?```', re.MULTILINE)
_INLINE_CODE_RE = re.compile(r'`([^`]+)`')
_LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')
_URL_RE = re.compile(r'https?://\S+')
_HASH_TAG_RE = re.compile(r'(?<!\w)#([A-Za-z0-9_]+)')
_LIST_MARKER_RE = re.compile(r'^\s*[-*]\s+', re.MULTILINE)
_ORDERED_LIST_RE = re.compile(r'^\s*\d+\.\s+', re.MULTILINE)
_HEADER_RE = re.compile(r'^\s*#{1,6}\s*', re.MULTILINE)
_WHITESPACE_RE = re.compile(r'\s+')


def _strip_emoji(text: str) -> str:
    out: list[str] = []
    for ch in text:
        # Remove most emoji/pictographs and variation selectors.
        if ord(ch) in (0xFE0F, 0x200D):
            continue
        cat = unicodedata.category(ch)
        if cat == 'So':
            continue
        out.append(ch)
    return ''.join(out)


def normalize_for_speech(text: str) -> str:
    value = text or ''
    value = _CODE_BLOCK_RE.sub(' code omitted ', value)
    value = _LINK_RE.sub(r'\1', value)
    value = _URL_RE.sub(' link ', value)
    value = _INLINE_CODE_RE.sub(r'\1', value)
    value = _HEADER_RE.sub('', value)
    value = _LIST_MARKER_RE.sub('', value)
    value = _ORDERED_LIST_RE.sub('', value)
    value = _HASH_TAG_RE.sub(r'\1', value)
    value = value.replace('&', ' and ')
    value = value.replace('@', ' at ')
    value = value.replace('*', ' ')
    value = value.replace('_', ' ')
    value = _strip_emoji(value)
    value = _WHITESPACE_RE.sub(' ', value).strip()
    return value

