"""Check the released HTML with an HTML parser and independently verify its script hash."""
import argparse
import base64
import hashlib
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from zipfile import ZipFile


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids, self.labels, self.anchors, self.scripts = set(), set(), [], {}
        self.harvest = None
        self.policy = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            assert a["id"] not in self.ids, "Duplicate HTML ID: " + a["id"]
            self.ids.add(a["id"])
        assert not any(k.lower().startswith("on") for k in a), "Inline event handler"
        assert "src" not in a and "srcset" not in a, "Unexpected external resource"
        if tag == "link":
            raise AssertionError("Unexpected stylesheet or resource link")
        if tag == "label" and "for" in a:
            self.labels.add(a["for"])
        if tag == "a":
            self.anchors.append(a)
        if tag == "script":
            kind = a.get("type", "executable")
            assert kind in {"application/json", "application/octet-stream", "executable"}
            self.harvest = a.get("id", kind)
            assert self.harvest not in self.scripts
            self.scripts[self.harvest] = ""
        if tag == "meta" and a.get("http-equiv") == "Content-Security-Policy":
            self.policy = a["content"]

    def handle_data(self, data):
        if self.harvest:
            self.scripts[self.harvest] += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.harvest = None


def check(path):
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    page.close()
    assert page.labels <= page.ids
    for a in page.anchors:
        if a["href"].startswith("#"):
            assert a["href"][1:] in page.ids
        else:
            assert a["href"].startswith("https://") and a["target"] == "_blank"
            assert set(a["rel"].split()) >= {"noopener", "noreferrer"}
    digest = base64.b64encode(hashlib.sha256(page.scripts["executable"].encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in page.policy and "connect-src 'none'" in page.policy
    index = json.loads(page.scripts["catalog"])
    n = len(index["records"])
    assert n == 400 and len(page.scripts) == n + 4
    for i in range(n):
        assert isinstance(json.loads(page.scripts[f"site-{i}"])["evidence"], list)
    assert len(json.loads(page.scripts["baseData"])["countryLabels"]) == 9
    archive = ZipFile(io.BytesIO(base64.b64decode(page.scripts["boundaryArchive"], validate=True)))
    assert archive.testzip() is None
    assert "GPL-3.txt" in archive.namelist()
    assert "Germany" in archive.read("germany-source.geojson").decode() or json.loads(archive.read("germany-source.geojson"))["features"]
    assert not re.search(r"\b(?:fetch|eval|XMLHttpRequest|WebSocket|EventSource)\s*\(", page.scripts["executable"])
    print(f"{n} site payloads, embedded boundary-source archive and script integrity verified. "
          f"File size {path.stat().st_size:,} bytes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    check(parser.parse_args().html)
