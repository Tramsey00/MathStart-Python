"""Bounded parsed-release reuse with full byte integrity checks on every load."""
from collections import OrderedDict
from copy import deepcopy
from threading import RLock
import re

from backend.content.releases import Release, ReleaseStore, inside, _inside_resolved
from backend.infrastructure.http.transport import unavailable


class VerifiedReleaseStore(ReleaseStore):
    """Retain at most two validated editions; never cache publication authority.

    The accepted loader validates schemas and cross-file semantics on a miss.
    Every hit compares every byte with the validated original, including the index,
    all page DTOs and all assets. Cached objects are private copies. DB gate,
    retention and descriptor validation remain in active_release at each call.
    """
    def __init__(self, root):
        super().__init__(root)
        self._editions = OrderedDict()
        self._lock = RLock()

    @staticmethod
    def _verified_bytes(release):
        files = {'index.json': release.index_raw}
        files.update({f'pages/{pk}.json': raw for pk, raw in release.page_raw.items()})
        for metadata, raw in release.assets.values():
            path = metadata['storage_key']
            if path in files and files[path] != raw:
                raise unavailable()
            files[path] = raw
        # These immutable bytes already live in Release. Compare them directly
        # on hits, retaining the original hash checks on first validation.
        return files

    def load(self, descriptor):
        return deepcopy(self._verified_release(descriptor))

    def read_delivery(self, descriptor, path):
        # The HTTP renderer only consumes one page. Keep all mutable data
        # private, including aliases and navigation, even for an unknown URL.
        release = self._verified_release(descriptor)
        ids = {alias['page_id'] for alias in release.index['aliases'] if alias['url'] == path}
        pages = {pk: deepcopy(page) for pk, page in release.pages.items()
                 if pk in ids or page['seo']['canonical_path'] == path}
        assets = {path: deepcopy(release.assets[path])} if path in release.assets else {}
        return Release(descriptor, deepcopy(release.index), release.index_raw, pages, assets, {})

    def read_catalogue(self, descriptor):
        # Keep full verification, but never copy the lesson trees for a listing.
        return deepcopy(self._verified_release(descriptor).index['catalogue'])

    def read_page(self, descriptor, slug):
        return deepcopy(self._verified_release(descriptor).page(slug))

    def _verified_release(self, descriptor):
        if (not isinstance(descriptor.release_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', descriptor.release_id)
                or not isinstance(descriptor.manifest_digest, str)
                or not re.fullmatch(r'[a-f0-9]{64}', descriptor.manifest_digest)
                or type(descriptor.fence_generation) is not int or descriptor.fence_generation <= 0):
            raise unavailable()
        key = (descriptor.operation_id, descriptor.release_id, descriptor.manifest_digest, descriptor.fence_generation)
        with self._lock:
            cached = self._editions.get(key)
            if cached is None:
                release = super().load(descriptor)
                cached = (release, self._verified_bytes(release))
                self._editions[key] = cached
                if len(self._editions) > 2:
                    self._editions.popitem(last=False)
            else:
                root = inside(self.root, descriptor.release_id)
                try:
                    for relative, original in cached[1].items():
                        raw = _inside_resolved(root, relative).read_bytes()
                        if raw != original:
                            raise unavailable()
                except OSError:
                    raise unavailable() from None
                self._editions.move_to_end(key)
            return cached[0]
