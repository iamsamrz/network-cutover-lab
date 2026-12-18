"""Check the six public report links and compare their extracted contents."""

import io
import json
import re
import sys
import zipfile
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin
from urllib.request import Request, urlopen


README = "https://raw.githubusercontent.com/iamsamrz/network-cutover-lab/main/README.md"
PROJECT = "https://github.com/users/iamsamrz/projects/2/views/1?pane=info"
PORTFOLIO = "https://www.samzemeer.com/#restore-closeout-demo"
REPORT_ROOT = "https://www.samzemeer.com/reports/docker-replay/"
ARCHITECTURES = ("AMD64", "ARM64")
MAX_DOWNLOAD = 4 * 1024 * 1024


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.project_json = []
        self.links = []
        self.in_project_json = False
        self.href = None
        self.label = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "script" and attributes.get("id") == "memex-data":
            self.in_project_json = True
        if tag == "a":
            self.href = attributes.get("href")
            self.label = []

    def handle_data(self, data):
        if self.in_project_json:
            self.project_json.append(data)
        if self.href is not None:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_project_json = False
        if tag == "a" and self.href is not None:
            label = " ".join("".join(self.label).split())
            self.links.append((label, self.href))
            self.href = None


def fetch(url):
    url = urldefrag(url).url
    request = Request(url, headers={"User-Agent": "NetworkCutoverLab-ReportCheck/1.0"})
    with urlopen(request, timeout=20) as response:
        if response.status != 200 or response.url != url:
            raise ValueError(f"unexpected HTTP status or redirect for {url}: {response.status} {response.url}")
        body = response.read(MAX_DOWNLOAD + 1)
    if len(body) > MAX_DOWNLOAD:
        raise ValueError(f"response exceeds the size limit: {url}")
    return body


def markdown_links(markdown):
    return re.findall(r"(?<!!)\[([^\]\n]+)\]\(([^\s)]+)\)", markdown)


def read_sources():
    readme = fetch(README).decode()
    project = Page(fetch(PROJECT).decode())
    portfolio = Page(fetch(PORTFOLIO).decode())
    details = json.loads("".join(project.project_json))
    return (
        ("Repository README", README, "{arch} reports ZIP", markdown_links(readme)),
        ("GitHub Project", PROJECT, "{arch} reports download", markdown_links(details["description"])),
        ("Live portfolio", PORTFOLIO, "Download {arch} reports", portfolio.links),
    )


def read_reports(payload):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        files = [entry for entry in archive.infolist() if not entry.is_dir()]
        if not files or sum(entry.file_size for entry in files) > MAX_DOWNLOAD:
            raise ValueError("unexpected ZIP contents or uncompressed size")
        reports = {entry.filename: archive.read(entry) for entry in files}
        if len(reports) != len(files):
            raise ValueError("ZIP contains duplicate report paths")
    return reports


def check_reports(reports):
    if "PROCEED → HOLD → ROLL BACK" not in reports["walkthrough.md"].decode():
        raise ValueError("Markdown walkthrough is missing the decision sequence")
    folder = "rollback-to-closeout/"
    decisions = json.loads(reports[folder + "decisions.json"])
    evidence = json.loads(reports[folder + "evidence.json"])
    timeline = json.loads(reports[folder + "timeline.json"])["steps"]
    if [decision["decision"] for decision in decisions] != ["proceed", "hold", "roll_back"]:
        raise ValueError("unexpected decision sequence")
    if len(evidence) != 3 or any(item["status"] != "verified" or item["differences"] for item in evidence):
        raise ValueError("expected three verified evidence records with no differences")
    if decisions != [step["decision"] for step in timeline] or evidence != [step["verification"] for step in timeline]:
        raise ValueError("decision or evidence records differ from the timeline")


def main():
    baseline = None
    for source, page_url, label_format, links in read_sources():
        for arch in ARCHITECTURES:
            label = label_format.format(arch=arch)
            urls = [urljoin(page_url, href) for text, href in links if text == label]
            expected_url = f"{REPORT_ROOT}public-replay-{arch.lower()}.zip"
            if urls != [expected_url]:
                raise ValueError(f"{source}: expected one {label!r} link to {expected_url}; found {urls}")
            try:
                reports = read_reports(fetch(urls[0]))
                check_reports(reports)
            except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
                raise ValueError(f"{source} {arch}: {error}") from error
            if baseline is None:
                baseline = reports
            if reports != baseline:
                changed = sorted(path for path in reports.keys() | baseline.keys() if reports.get(path) != baseline.get(path))
                raise ValueError(f"{source} {arch}: mismatched report files: {', '.join(changed)}")
            print(f"{source} {arch}: anonymous download passed; {len(reports)} files match", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        sys.exit(f"Report link check failed: {error}")
