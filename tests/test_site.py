"""Unit tests for the Land Grow Realty static site.

Run with:  python3 -m pytest tests -q
"""
import glob
import json
import os
import re

import pytest
from PIL import Image

from conftest import ROOT

DOMAIN = "https://landgrowrealty.com"
HOME_TITLE = "Land Grow Realty - 3 BHK Villas in Mohali and Kharar"
BLOG_PAGES = ["index.html", "page-2.html", "page-3.html", "page-4.html", "page-5.html"]


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def all_html():
    return ["index.html"] + sorted(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "blog", "*.html")))


def article_files():
    return sorted(
        os.path.basename(p)
        for p in glob.glob(os.path.join(ROOT, "blog", "*.html"))
        if os.path.basename(p) != "index.html" and not os.path.basename(p).startswith("page-")
    )


def cards(html):
    return re.findall(r'<a class="post" href="([^"]+)"', html)


def jsonld(html):
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


# ---------------------------------------------------------------- 1. pagination
def test_blog_has_nine_articles_per_page():
    counts = [len(cards(read("blog/" + p))) for p in BLOG_PAGES]
    assert counts[:-1] == [9, 9, 9, 9]
    assert 1 <= counts[-1] <= 9
    assert not os.path.exists(os.path.join(ROOT, "blog", f"page-{len(BLOG_PAGES) + 1}.html"))


def test_every_article_listed_exactly_once_across_pages():
    listed = [c for p in BLOG_PAGES for c in cards(read("blog/" + p))]
    assert len(listed) == len(set(listed)), "an article appears on two pages"
    assert sorted(listed) == article_files(), "an article is missing from the blog pages"


@pytest.mark.parametrize("n,name", list(enumerate(BLOG_PAGES, 1)))
def test_pagination_nav_marks_current_page_and_prev_next(n, name):
    html = read("blog/" + name)
    nav = re.search(r'<nav class="pager".*?</nav>', html, re.S).group(0)
    current = re.findall(r'<a href="([^"]+)" aria-current="page"', nav)
    assert current == [name]
    assert ('rel="prev"' in nav) == (n > 1)
    assert ('rel="next"' in nav) == (n < len(BLOG_PAGES))
    for target in re.findall(r'href="([^"]+)"', nav):
        assert os.path.exists(os.path.join(ROOT, "blog", target))


def test_blog_pages_have_unique_titles_and_canonicals_and_rel_links():
    titles, canons = set(), set()
    for n, name in enumerate(BLOG_PAGES, 1):
        html = read("blog/" + name)
        titles.add(re.search(r"<title>(.*?)</title>", html).group(1))
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', html).group(1)
        canons.add(canon)
        expected = f"{DOMAIN}/blog/" if n == 1 else f"{DOMAIN}/blog/page-{n}.html"
        assert canon == expected
        if n > 1:
            assert '<link rel="prev"' in html
        if n < len(BLOG_PAGES):
            assert '<link rel="next"' in html
        items = jsonld(html)[0]["mainEntity"]["itemListElement"]
        assert len(items) == len(cards(html))
    assert len(titles) == len(BLOG_PAGES) and len(canons) == len(BLOG_PAGES)


def test_sitemap_lists_blog_pages():
    sm = read("sitemap.xml")
    for n in range(2, len(BLOG_PAGES) + 1):
        assert f"{DOMAIN}/blog/page-{n}.html" in sm


def test_pagination_works_in_browser(page, base_url):
    page.goto(base_url + "/blog/index.html")
    assert page.locator("a.post").count() == 9
    page.click('.pager a[rel="next"]')
    page.wait_for_url("**/blog/page-2.html")
    assert page.locator("a.post").count() == 9
    assert page.locator('.pager [aria-current="page"]').inner_text() == "2"
    page.click('.pager a[aria-label="Page 5"]')
    page.wait_for_url("**/blog/page-5.html")
    assert page.locator('.pager a[rel="next"]').count() == 0


def test_pagination_fits_on_phone(phone, base_url):
    phone.goto(base_url + "/blog/page-3.html")
    overflow = phone.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    assert not overflow
    assert phone.locator(".pager").is_visible()


# ---------------------------------------------------------- 2. blog -> home hero
def _hero_in_view(pg):
    pg.wait_for_timeout(1200)
    assert pg.evaluate("window.scrollY") == 0
    box = pg.locator("#top h1").bounding_box()
    vh = pg.evaluate("window.innerHeight")
    assert box and 0 <= box["y"] < vh


def test_home_link_from_blog_opens_hero(page, base_url):
    page.goto(base_url + "/blog/rent-vs-buy.html")
    page.click('header nav[aria-label="Sections"] >> text=Home')
    page.wait_for_url("**/index.html#top")
    _hero_in_view(page)


def test_logo_from_blog_opens_hero(page, base_url):
    page.goto(base_url + "/blog/page-2.html")
    page.click('header a[aria-label="Land Grow Realty home"]')
    page.wait_for_url("**/index.html#top")
    _hero_in_view(page)


def test_home_link_in_phone_menu_opens_hero(phone, base_url):
    phone.goto(base_url + "/blog/stamp-duty-registration-charges-punjab.html")
    phone.click(".m-menu summary")
    phone.click('.m-menu nav >> text=Home')
    phone.wait_for_url("**/index.html#top")
    _hero_in_view(phone)


def test_every_blog_page_has_home_link_first():
    for f in all_html()[1:]:
        head = read(f).split("</header>")[0]
        for nav in re.findall(r'<nav aria-label="(?:Sections|Mobile menu)".*?</nav>', head, re.S):
            first = re.search(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav)
            assert first.group(1) == "../index.html#top" and first.group(2) == "Home", f


# -------------------------------------------------------- 3. blog -> gallery
def _gallery_fills_screen(pg):
    pg.wait_for_timeout(1500)
    top = pg.evaluate("document.getElementById('gallery').getBoundingClientRect().top")
    assert abs(top) <= 2, f"gallery starts {top}px from the top of the screen"
    vh = pg.evaluate("window.innerHeight")
    h = pg.evaluate("document.getElementById('gallery').getBoundingClientRect().height")
    assert h >= vh
    assert pg.get_by_text("INSIDE THE VILLA").is_visible()


def test_gallery_link_from_blog_fills_screen(page, base_url):
    page.goto(base_url + "/blog/rent-vs-buy.html")
    page.click('header nav[aria-label="Sections"] >> text=Gallery')
    page.wait_for_url("**/index.html#gallery")
    _gallery_fills_screen(page)


def test_gallery_link_survives_late_layout_shift(page, base_url):
    # Simulates web fonts/images arriving late and pushing content down.
    page.add_init_script(
        "window.addEventListener('DOMContentLoaded',function(){setTimeout(function(){"
        "var d=document.createElement('div');d.style.height='300px';"
        "document.querySelector('#overview').prepend(d);},300);});"
    )
    page.goto(base_url + "/index.html#gallery")
    _gallery_fills_screen(page)


def test_gallery_link_on_phone(phone, base_url):
    phone.goto(base_url + "/blog/rent-vs-buy.html")
    phone.click(".m-menu summary")
    phone.click('.m-menu nav >> text=Gallery')
    phone.wait_for_url("**/index.html#gallery")
    _gallery_fills_screen(phone)


def test_landing_does_not_fight_a_visitor_who_scrolls(page, base_url):
    page.goto(base_url + "/index.html#gallery")
    page.mouse.wheel(0, 900)
    page.wait_for_timeout(1500)
    top = page.evaluate("document.getElementById('gallery').getBoundingClientRect().top")
    assert top < -100, "page jumped back to the gallery after the visitor scrolled"


def test_plain_home_link_still_opens_at_top(page, base_url):
    page.goto(base_url + "/index.html")
    page.wait_for_timeout(1000)
    assert page.evaluate("window.scrollY") == 0


# ------------------------------------------------------ 4. title + description
def test_home_title_tag():
    html = read("index.html")
    assert re.search(r"<title>(.*?)</title>", html).group(1) == HOME_TITLE
    for attr in ('property="og:title"', 'name="twitter:title"'):
        assert f'<meta {attr} content="{HOME_TITLE}">' in html


def test_home_meta_description_has_cta_and_right_length():
    html = read("index.html")
    desc = re.search(r'<meta name="description" content="([^"]+)"', html).group(1)
    assert 140 <= len(desc) <= 155, len(desc)
    assert "Book a site visit" in desc and "70094 47110" in desc
    assert "Mohali" in desc and "Kharar" in desc


def test_title_shows_in_browser_tab(page, base_url):
    page.goto(base_url + "/index.html")
    assert page.title() == HOME_TITLE


# ------------------------------------------------------- 5. logo in search results
def test_no_placeholder_domain_left():
    for f in all_html() + ["sitemap.xml", "robots.txt"]:
        assert "YOUR-DOMAIN" not in read(f), f


def test_every_page_canonical_uses_real_domain():
    for f in all_html():
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', read(f)).group(1)
        assert canon.startswith(DOMAIN + "/"), f


def test_favicon_files_meet_google_size_rules():
    ico = Image.open(os.path.join(ROOT, "favicon.ico"))
    assert (48, 48) in ico.info.get("sizes", set()) or ico.size == (48, 48)
    for n in (48, 96, 192):
        im = Image.open(os.path.join(ROOT, f"images/favicon-{n}.png"))
        assert im.size == (n, n) and n % 48 == 0


def test_every_page_links_favicons_that_exist():
    for f in all_html():
        html = read(f)
        links = re.findall(r'<link rel="icon"[^>]*href="([^"]+)"', html)
        assert any("favicon-48.png" in l for l in links), f
        for l in links:
            path = os.path.normpath(os.path.join(ROOT, os.path.dirname(f), l))
            assert os.path.exists(path), (f, l)


def test_organization_logo_and_website_schema():
    graph = jsonld(read("index.html"))[0]["@graph"]
    org = next(x for x in graph if x["@type"] == "RealEstateAgent")
    logo = org["logo"]["url"] if isinstance(org["logo"], dict) else org["logo"]
    assert logo == DOMAIN + "/images/logo.png"
    assert os.path.exists(os.path.join(ROOT, "images/logo.png"))
    site = next(x for x in graph if x["@type"] == "WebSite")
    assert site["name"] == "Land Grow Realty" and site["url"] == DOMAIN + "/"


# --------------------------------------------------------------- regressions
def test_all_jsonld_parses():
    for f in all_html():
        jsonld(read(f))


def test_all_internal_links_resolve():
    bad = []
    for f in all_html():
        for h in re.findall(r'href="([^"#:?]+)(?:#[^"]*)?"', read(f)):
            if h.startswith(("http", "mailto", "tel", "//")):
                continue
            if not os.path.exists(os.path.normpath(os.path.join(ROOT, os.path.dirname(f), h))):
                bad.append((f, h))
    assert not bad, bad[:10]


def test_phone_menu_still_on_every_page():
    for f in all_html():
        assert read(f).count('class="m-menu"') == 1, f


def test_no_script_errors_on_key_pages(page, base_url):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    for p in ["/index.html", "/index.html#gallery", "/blog/index.html", "/blog/page-5.html",
              "/blog/house-construction-cost-per-sq-ft.html"]:
        page.goto(base_url + p)
        page.wait_for_timeout(300)
    assert not errors, errors


# ------------------------------------------------------------ round 2 changes
def test_no_en_or_em_dashes_anywhere():
    for f in all_html():
        found = re.findall(r".{0,20}[\u2013\u2014].{0,20}", read(f))
        assert not found, (f, found[:3])


def test_calculator_still_shows_a_range_without_dashes(page, base_url):
    page.goto(base_url + "/blog/house-construction-cost-per-sq-ft.html")
    out = page.locator("#cc-out").inner_text()
    assert " to " in out and "\u2013" not in out


def test_contact_form_comes_before_faq_on_home():
    html = read("index.html")
    assert html.index('<section id="enquire"') < html.index('<section id="faq"')
    assert html.index('<section id="location"') < html.index('<section id="enquire"')


def test_menus_list_enquiry_before_faq_on_every_page():
    for f in all_html():
        head = read(f).split("</header>")[0]
        for nav in re.findall(r'<nav aria-label="(?:Sections|Mobile menu)".*?</nav>', head, re.S):
            assert nav.index("#enquire") < nav.index("#faq"), f


def test_floor_plan_notes_centred_beside_plans(page, base_url):
    page.goto(base_url + "/index.html")
    plans = page.locator("#plan > div:nth-of-type(2) > div").nth(0).bounding_box()
    notes = page.locator("#plan > div:nth-of-type(2) > div").nth(1).bounding_box()
    # side by side on desktop, and vertically centred on each other
    assert notes["x"] > plans["x"] + plans["width"] - 1
    c1 = plans["y"] + plans["height"] / 2
    c2 = notes["y"] + notes["height"] / 2
    assert abs(c1 - c2) <= 2, (c1, c2)


def test_floor_plan_stacks_cleanly_on_phone(phone, base_url):
    phone.goto(base_url + "/index.html")
    assert not phone.evaluate("document.documentElement.scrollWidth > window.innerWidth")
