"""Offline discovery only. No candidate gets fetched."""
import gzip
import sys
import tempfile
import threading
import unittest
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import http_download
from providers import extract_pdf_candidates


class PDFCandidateTests(unittest.TestCase):
    def test_relative_absolute_and_cross_origin_in_document_order(self):
        html = '''<nav><a href="../report.PDF#page=1">Read</a></nav>
                  <a href="https://example.org/report.PDF">Duplicate</a>
                  <a href="/brief.pdf">Brief</a>
                  <footer><a href="https://cdn.example.org/my.pdf">Malaysia</a></footer>'''
        self.assertEqual(extract_pdf_candidates(html, 'https://example.org/reports/index.html'), [
            'https://example.org/report.PDF', 'https://example.org/brief.pdf', 'https://cdn.example.org/my.pdf',
        ])

    def test_escaped_script_and_html_agree_without_losing_query_variants(self):
        html = r'''<script>data = "{\"url\":\"https://example.org/report.pdf?v=12\"}"</script>
                   <a href="https://example.org/report.pdf?v=12">Full report</a>
                   <a href="https://example.org/report.pdf?v=13&amp;lang=zh#page=2">Translation</a>
                   <script>{"file":"extra.pdf"}</script>'''
        self.assertEqual(extract_pdf_candidates(html, 'https://example.org/docs/'), [
            'https://example.org/report.pdf?v=12', 'https://example.org/report.pdf?v=13&lang=zh',
            'https://example.org/docs/extra.pdf',
        ])

    def test_malformed_link_does_not_discard_other_links(self):
        html = '<a href="a.pdf"></a><a href="https://[broken/x.pdf"></a><a href="b.pdf"></a>'
        self.assertEqual(extract_pdf_candidates(html, 'https://example.org/'), [
            'https://example.org/a.pdf', 'https://example.org/b.pdf',
        ])

    def test_bad_markup_still_allows_pdf_fallback(self):
        html = '<a href="a.pdf"></a><![invalid]><script>{"file":"b.pdf"}</script>'
        with warnings.catch_warnings(record=True) as notices:
            links = extract_pdf_candidates(html, 'https://example.org/')
        for notice in notices:
            self.assertIs(notice.category, RuntimeWarning)
            self.assertIn('incomplete', str(notice.message))
        self.assertEqual(links, ['https://example.org/a.pdf', 'https://example.org/b.pdf'])

    def test_interrupted_parser_warns_and_keeps_links(self):
        # Recent HTMLParser releases tolerate unknown marked sections. Force the error path separately.
        html = '<a href="a.pdf"></a><script>{"file":"b.pdf"}</script>'
        for error in (AssertionError, NotImplementedError):
            with self.subTest(error=error), patch('providers._LinkParser.close', side_effect=error):
                with self.assertWarnsRegex(RuntimeWarning, 'incomplete'):
                    links = extract_pdf_candidates(html, 'https://example.org/')
                self.assertEqual(links, ['https://example.org/a.pdf', 'https://example.org/b.pdf'])

    def test_probe_reads_gzip_html_after_redirect_without_following_attachments(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                if self.path == '/start':
                    self.send_response(302)
                    self.send_header('Location', '/reports/index')
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                self.send_header('Content-Encoding', 'gzip')
                self.end_headers()
                self.wfile.write(gzip.compress(b'<a href="report.pdf">Full report</a>'))

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, tempfile.TemporaryDirectory() as tmp:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f'http://public.test:{server.server_port}'
            try:
                with patch.object(http_download.NetworkPolicy, '_resolve_public_addresses', return_value=['127.0.0.1']):
                    page = http_download.probe_url(origin + '/start', staging_dir=Path(tmp),
                                                   policy=http_download.NetworkPolicy(allow_http=True))
                self.assertEqual(seen, ['/start', '/reports/index'])
                self.assertTrue(page.is_html)
                self.assertEqual(page.headers['content-type'], 'text/html')
                self.assertEqual(extract_pdf_candidates(page.body.decode(), page.final_url),
                                 [origin + '/reports/report.pdf'])
            finally:
                server.shutdown()
                thread.join()
