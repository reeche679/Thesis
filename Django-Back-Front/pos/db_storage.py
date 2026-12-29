"""
Database-backed file storage for hosts with a read-only disk (Vercel).

Enabled by ``USE_DB_FILE_STORAGE`` in settings. ``FileField`` keeps working as
before: files are saved to ``StoredFile`` rows and served from ``MEDIA_URL``.
"""

from __future__ import annotations

import mimetypes
import posixpath
from urllib.parse import urljoin

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.http import Http404, HttpResponse
from django.utils.encoding import filepath_to_uri
from django.utils.http import content_disposition_header

# Types a browser may display directly. Anything else is downloaded, so an
# uploaded HTML or SVG file cannot run script on this site.
_INLINE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "application/pdf"}


class DatabaseStorage(Storage):
    @staticmethod
    def _rows(name: str):
        # Imported here because storage can be built before apps are loaded.
        from pos.models import StoredFile

        return StoredFile.objects.filter(name=name.replace("\\", "/"))

    def _open(self, name, mode="rb"):
        data = self._rows(name).values_list("content", flat=True).first()
        if data is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(data), name=name)

    def _save(self, name, content):
        from pos.models import StoredFile

        name = name.replace("\\", "/")
        if hasattr(content, "seek"):
            content.seek(0)
        StoredFile.objects.create(name=name, content=b"".join(content.chunks()))
        return name

    def delete(self, name):
        self._rows(name).delete()

    def exists(self, name):
        return self._rows(name).exists()

    def size(self, name):
        with self.open(name) as f:
            return f.size

    def url(self, name):
        return urljoin(settings.MEDIA_URL, filepath_to_uri(name))


def serve_db_file(request, path):
    """Serve a ``MEDIA_URL`` request from the database."""
    try:
        with DatabaseStorage().open(path) as f:
            data = f.read()
    except FileNotFoundError:
        raise Http404("File not found")

    content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    inline = content_type in _INLINE_TYPES
    response = HttpResponse(data, content_type=content_type if inline else "application/octet-stream")
    if not inline:
        response["Content-Disposition"] = content_disposition_header(True, posixpath.basename(path))
    return response
