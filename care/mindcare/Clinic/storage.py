"""File storage that keeps uploaded files in the database, so they survive Render redeploys."""
import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.http import Http404, HttpResponse
from django.utils.deconstruct import deconstructible
from django.views.decorators.http import require_GET


@deconstructible
class DatabaseStorage(Storage):
    def __init__(self, prefix=''):
        self.prefix = prefix

    def _model(self):
        from .models import StoredFile
        return StoredFile

    def _plain(self, name):
        return str(name).replace('\\', '/').lstrip('/')

    def _clean(self, name):
        return self.prefix + self._plain(name)

    def _open(self, name, mode='rb'):
        row = self._model().objects.filter(name=self._clean(name)).first()
        if row is None:
            raise FileNotFoundError(name)
        return ContentFile(bytes(row.data), name=name)

    def _save(self, name, content):
        name = self._plain(name)
        key = self._clean(name)
        content.seek(0)
        data = content.read()
        content_type = getattr(content, 'content_type', '') or mimetypes.guess_type(name)[0] or 'application/octet-stream'
        self._model().objects.update_or_create(
            name=key, defaults={'data': data, 'content_type': content_type[:100]},
        )
        return name

    def exists(self, name):
        return self._model().objects.filter(name=self._clean(name)).exists()

    def delete(self, name):
        self._model().objects.filter(name=self._clean(name)).delete()

    def size(self, name):
        row = self._model().objects.filter(name=self._clean(name)).first()
        return len(bytes(row.data)) if row else 0

    def url(self, name):
        from django.conf import settings
        return settings.MEDIA_URL + self._clean(name)

    def get_available_name(self, name, max_length=None):
        name = self._plain(name)
        if self.exists(name):
            return super().get_available_name(name, max_length)
        return name


def _find_bundled(path):
    """Photos that ship with the code (media/ in the repo) survive every deploy.
    Try the exact path first, then the same file name anywhere under media/."""
    import os
    from django.conf import settings
    from django.utils._os import safe_join
    root = str(settings.MEDIA_ROOT)
    try:
        exact = safe_join(root, path)
    except Exception:
        return None
    if os.path.isfile(exact):
        return exact
    wanted = os.path.basename(path)
    if not wanted:
        return None
    for folder, _dirs, files in os.walk(root):
        if wanted in files:
            return os.path.join(folder, wanted)
    return None


@require_GET
def stored_media(request, path):
    from .models import StoredFile
    if path.startswith('private/'):
        raise Http404
    row = StoredFile.objects.filter(name=path).first()
    if row is None:
        found = _find_bundled(path)
        if found is None:
            raise Http404
        import mimetypes
        with open(found, 'rb') as handle:
            data = handle.read()
        response = HttpResponse(data, content_type=mimetypes.guess_type(found)[0] or 'application/octet-stream')
        response['Cache-Control'] = 'public, max-age=3600'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
    response = HttpResponse(bytes(row.data), content_type=row.content_type or 'application/octet-stream')
    response['Cache-Control'] = 'public, max-age=86400'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
