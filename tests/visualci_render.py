'''
Pytest plugin for VisualCI: renders the pages of every document a test builds.

Load it with `pytest -p visualci_render` (tests/ on PYTHONPATH) and set
VISUALCI_OUT to a directory. Each document a test creates in memory, or opens
and then changes (the first five per test), has its first pages rendered with PyMuPDF to
`$VISUALCI_OUT/<test file>/<test name>/<n>-p<page>.png`, just before the
document is closed or at the end of the test.
'''

import os
import re

import pymupdf
import pytest

OUT = os.environ.get('VISUALCI_OUT')
MAX_PAGES = 4
# Loop and memory tests build hundreds of documents; the first few are enough.
MAX_DOCS = 5
DPI = 96
# docs/samples/code-printer.py prints the time of the run and lists the sample
# files in directory order, so its pages differ between runs of the same commit.
SKIP = ('code-printer.py',)

_docs = []          # documents created or opened during the current test
_rendered = set()   # ids of documents already rendered in this test
_test = None        # (file, name) of the current test


def _clean(s):
    return re.sub(r'[^\w.\-]+', '-', s).strip('-')[:120]


def _render(doc):
    if _test is None or id(doc) in _rendered:
        return
    try:
        if doc.is_closed or not doc.is_pdf and doc.name:
            return
        # Leave out input files the test only read: a document built in memory,
        # or one the test changed, is output.
        if doc.name and not doc.is_dirty:
            return
        if len(_rendered) >= MAX_DOCS:
            return
        _rendered.add(id(doc))
        n = len(_rendered)
        folder = os.path.join(OUT, *_test)
        os.makedirs(folder, exist_ok=True)
        for i in range(min(doc.page_count, MAX_PAGES)):
            pix = doc[i].get_pixmap(dpi=DPI)
            if pix.width * pix.height > 25_000_000:
                continue
            pix.save(os.path.join(folder, f'{n}-p{i + 1}.png'))
    except Exception as e:  # never fail a test because of the screenshots
        print(f'visualci_render: {_test}: {e}')


if OUT:
    _init = pymupdf.Document.__init__
    _close = pymupdf.Document.close

    def __init__(self, *args, **kwargs):
        _init(self, *args, **kwargs)
        if _test is not None:
            _docs.append(self)

    def close(self, *args, **kwargs):
        _render(self)
        return _close(self, *args, **kwargs)

    pymupdf.Document.__init__ = __init__
    pymupdf.Document.close = close


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    global _test
    if not OUT or any(s in item.name for s in SKIP):
        yield
        return
    _docs.clear()
    _rendered.clear()
    _test = (_clean(os.path.basename(item.fspath)), _clean(item.name))
    try:
        yield
    finally:
        for doc in list(_docs):
            _render(doc)
        _docs.clear()
        _test = None
