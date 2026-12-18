"""Shared fixtures: a local static server for the site and a headless browser."""
import functools
import http.server
import os
import socketserver
import threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def root():
    return ROOT


@pytest.fixture(scope="session")
def base_url():
    handler = functools.partial(_Quiet, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        kwargs = {}
        if os.path.exists("/usr/bin/google-chrome"):
            kwargs["executable_path"] = "/usr/bin/google-chrome"
        b = p.chromium.launch(**kwargs)
        yield b
        b.close()


def _offline(route):
    # Keep tests fast and deterministic: only the local site is loaded.
    if route.request.url.startswith("http://127.0.0.1"):
        route.continue_()
    else:
        route.abort()


@pytest.fixture()
def page(browser):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    pg = ctx.new_page()
    pg.route("**/*", _offline)
    yield pg
    ctx.close()


@pytest.fixture()
def phone(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 760}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.route("**/*", _offline)
    yield pg
    ctx.close()
