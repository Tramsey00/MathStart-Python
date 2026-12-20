"""Catalogue publication must include bank context and still reject altered HTML."""
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import httpx

from backend.content.participant import PreparedPublication
from backend.content.publication import PublicationConflict


class AssistedPublicationTests(unittest.TestCase):
    def run_verification(self, topics, *, tamper=False, engine=True):
        origin = 'https://publication.example'
        page = {'seo': {'canonical_path': '/materials'}}
        catalogue = {'topics': [{'id': 7, 'slug': 'synthetic-topic'}]}
        release = SimpleNamespace(index_raw=b'index', assets={}, index={
            'system_urls': [], 'catalogue': catalogue, 'redirects': [], 'aliases': [],
            'pages': [{'id': 1, 'canonical_path': '/materials'}]},
            page_path=lambda path: page, renderer_context=lambda page, params: {})
        obj = PreparedPublication.__new__(PreparedPublication)
        obj.engine = object() if engine else None
        obj.previous = None
        obj.release_root = obj.artifact_root = 'unused'
        obj._bound = MagicMock()
        obj._receipt = MagicMock(return_value='verified')
        obj._verify = MagicMock(return_value=(release, 'unused', {'public_urls': ['/materials']}))
        expected = '<html>' + ','.join(topics) + '</html>'
        def response(request):
            path = request.url.path
            data = {'/_content/index.json': b'index', '/materials': (expected + ('changed' if tamper else '')).encode(),
                    '/sitemap.xml': ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>' + origin + '/materials</loc></url></urlset>').encode(),
                    '/robots.txt': ('User-agent: *\nAllow: /\nDisallow: /admin/\n\nSitemap: ' + origin + '/sitemap.xml\n').encode()}
            return httpx.Response(200, content=data[path], headers={'cache-control': 'no-store' if path == '/_content/index.json' else 'no-cache'})
        factory = httpx.Client
        uow = MagicMock()
        with patch('backend.content.participant.httpx.Client', side_effect=lambda **kw: factory(transport=httpx.MockTransport(response), **kw)), \
             patch('backend.infrastructure.uow.UnitOfWork', return_value=uow), \
             patch('backend.assessment.reads.assisted_topic_slugs', return_value=topics) as assisted, \
             patch('frontend.rendering.PublicRenderer', return_value=lambda page, context, url: '<html>' + ','.join(context['assisted_topics']) + '</html>'):
            result = obj.verify_public(None, {'release_id': 'B', 'output_manifest_digest': 'digest', 'origin': origin}, 'plan')
            assisted.assert_called_once_with(uow.__enter__.return_value.session, catalogue)
            uow.__enter__.return_value.session.execute.assert_called_once()
            return result

    def test_constructor_retains_engine(self):
        obj = PreparedPublication.__new__(PreparedPublication)
        engine = object()
        plan = dict(version='prepared-publication-v1', kind='publish', release_id='B',
                    origin='https://publication.example', previous=None, changes=[])
        for name in ('manifest_digest', 'input_receipt_digest', 'output_manifest_digest', 'before_digest', 'after_digest'):
            plan[name] = 'a' * 64
        with patch.object(PreparedPublication, '_verify', side_effect=RuntimeError('stop before files')):
            with self.assertRaisesRegex(RuntimeError, 'stop before files'):
                obj.__init__(plan, engine=engine, input_root='input', output_root='output',
                             release_root='release', artifact_root='artifact')
        self.assertIs(obj.engine, engine)

    def test_abort_proof_constructor(self):
        from backend.content.participant import PrecommitProof
        obj = PrecommitProof({'previous': None}, 'unused')
        self.assertIsNone(obj.previous)

    def test_empty_bank(self):
        self.assertEqual(self.run_verification([]), 'verified')

    def test_published_bank(self):
        self.assertEqual(self.run_verification(['synthetic-topic']), 'verified')

    def test_html_tampering_is_rejected(self):
        with self.assertRaises(PublicationConflict):
            self.run_verification(['synthetic-topic'], tamper=True)

    def test_missing_database_is_rejected(self):
        with self.assertRaises(PublicationConflict):
            self.run_verification(['synthetic-topic'], engine=False)
