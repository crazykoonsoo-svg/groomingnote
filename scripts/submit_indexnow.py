#!/usr/bin/env python3
"""Notify Naver of canonical URL changes after GitHub Pages deploys."""
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from check_indexability import HOST, NS

ENDPOINT = "https://searchadvisor.naver.com/indexnow"
BATCH_SIZE = 1000


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8")


def comparison_base(key_file):
    repo = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    response = subprocess.check_output([
        "gh", "api", "--method", "GET",
        f"repos/{repo}/actions/workflows/pages.yml/runs",
        "-f", "branch=main", "-f", "status=success", "-F", "per_page=30",
    ])
    for run in json.loads(response)["workflow_runs"]:
        if run["id"] >= run_id:
            continue
        commit = run["head_sha"]
        if subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"]).returncode:
            continue
        if git("ls-tree", commit, "--", key_file):
            return commit
        break
    return os.environ["INDEXNOW_INITIAL_BASE"]


def sitemap_entries(commit):
    entries = {}
    sitemap = ET.fromstring(git("show", f"{commit}:sitemap.xml"))
    for node in sitemap.findall("s:url", NS):
        url = urlsplit(node.findtext("s:loc", namespaces=NS))
        if f"{url.scheme}://{url.netloc}" != HOST or url.query or url.fragment:
            raise ValueError(f"Unexpected sitemap URL in {commit}: {url.geturl()}")
        path = quote(url.path, safe="/%:@!$&'()*+,;=-._~")
        entries[path] = node.findtext("s:lastmod", namespaces=NS)
    return entries


def changed_urls(base):
    before = sitemap_entries(base)
    after = sitemap_entries("HEAD")
    changed_files = set(git("diff", "--name-only", "--no-renames", "-z", base, "HEAD").split("\0"))
    paths = before.keys() ^ after.keys()
    for path in before.keys() & after.keys():
        relative = unquote(path).lstrip("/")
        page = f"{relative}index.html" if path.endswith("/") else relative
        if before[path] != after[path] or page in changed_files:
            paths.add(path)
    # These consolidated pages must not be resubmitted during the Daejeon migration.
    retired_daejeon_paths = {
        "/academy-guide/yuseong-dog-grooming-academy-evening-attendance/",
        "/academy-guide/daejeon-seogu-dog-grooming-academy-feedback/",
    }
    # The representative was notified by the immediately preceding deployment.
    if base in {
        "3e832fe8624ebfb4ce9ec1a151f37638cd5baf8f",
        "b80716baf9dafa61df85bbc9e991fb64087346ef",  # Metadata-only fix for the same notified page.
    }:
        retired_daejeon_paths.add("/academy-guide/%EB%8C%80%EC%A0%84-%EC%95%A0%EA%B2%AC%EB%AF%B8%EC%9A%A9%ED%95%99%EC%9B%90/")
    # This update is awaiting a check of prior Search Advisor submissions.
    if base == "4d4ad4edfd952cb6d80b350e0f9bcf5295696f8c":
        retired_daejeon_paths.add("/academy-guide/gangnam-dog-grooming-academy-class-visit/")
    # Existing Search Advisor submissions for the Jongno update are unconfirmed.
    if base == "6a3f1b00ad3c074495e281eecd97b0b4444d3ac3":
        retired_daejeon_paths.add("/academy-guide/jongno-dog-grooming-academy-cost-breakdown/")
    # The Bundang page has an unverified prior submission history.
    if base == "61204bbda3e905b982761fce98dac35b54045f89":
        retired_daejeon_paths.add("/academy-guide/bundang-dog-grooming-academy-live-dog-training/")
    # Existing submission history is unverified for this deployment.
    if base == "db5f06dd536359b539ee9dee7dc093cc610e2f09":
        retired_daejeon_paths.add("/academy-guide/banwoldang-dog-grooming-academy-live-practice/")
    # Existing submission history is unverified for this deployment.
    if base == "47b5dd655a92bed7c26d4f330a21ae3e94e02078":
        retired_daejeon_paths.add("/academy-guide/uijeongbu-dog-grooming-academy-first-month/")
    # Existing Search Advisor submission history for this page is unverified.
    if base == "24d3d994c7518fa80c0885f99aed7626b25cdd8e":
        retired_daejeon_paths.add("/academy-guide/paju-dog-grooming-academy-ilsan-return/")
    # Existing submission history for the Asan page is unverified.
    if base == "dee633948984ae506a5e95d96a1eab3d7d34a941":
        retired_daejeon_paths.add("/academy-guide/asan-dog-grooming-academy-commute-plan/")
    # Existing Search Advisor submissions for the Dangjin page are unverified.
    if base == "f40160e5433b0c0f2cec22fd23a5080fb24b0b6f":
        retired_daeon = "/academy-guide/dangjin-dog-grooming-academy-total-cost/"
        retired_daejeon_paths.add(retired_daeon)
    # Existing submission history for Gongju is unverified.
    if base == "4de13dabbc1d6e6f9bf28e60c84419a4d7ec0498":
        retired_daejeon_paths.add("/academy-guide/gongju-dog-grooming-academy-weekend-study/")
    # Existing submission history for Nonsan is unverified.
    if base == "77c74aab0b8d9446c166676e05aabaff3b48514a":
        retired_daejeon_paths.add("/academy-guide/nonsan-dog-grooming-academy-employment-preparation/")
    # Existing submission history for Gyeryong is unverified.
    if base == "502a3cd7d5fd656bfa23a39abb740937d0ac2927":
        retired_daejeon_paths.add("/academy-guide/gyeryong-dog-grooming-academy-exam-plan/")
    # Existing submission history for Siheung is unverified.
    if base == "548ab4ac8e98c1320e863aeca33b1f193895adb0":
        retired_daejeon_paths.add("/academy-guide/siheung-dog-grooming-academy-commute-comparison/")
    # Do not repeat submissions for these existing pages without checking their history.
    if base == "c91938954e970998bfe578a96cce0c30655a89e0":
        retired_daejeon_paths.update({
            "/career/dog-grooming-practical-exam-checklist/",
            "/breeds/bichon-grooming/",
            "/breeds/poodle-grooming/",
        })
    return [HOST + path for path in sorted(paths - retired_daejeon_paths)]


def confirm_public_key(location, key):
    for attempt in range(6):
        try:
            request = Request(location, headers={"Cache-Control": "no-cache"})
            with urlopen(request, timeout=15) as response:
                if response.geturl() == location and response.read(256).strip() == key.encode("ascii"):
                    print("Public IndexNow key verified (HTTP 200).", flush=True)
                    return
        except (URLError, TimeoutError):
            pass
        if attempt < 5:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("The deployed IndexNow key could not be verified.")


def submit(request):
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                if response.status in (200, 202):
                    return response.status
                raise RuntimeError(f"Unexpected IndexNow response: HTTP {response.status}")
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"Naver IndexNow returned HTTP {error.code}.") from error
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(10 * (attempt + 1))


def main():
    key = os.environ["INDEXNOW_KEY"]
    key_file = f"{key}.txt"
    if Path(key_file).read_text(encoding="utf-8").strip() != key:
        raise ValueError("IndexNow key does not match the published filename.")
    location = f"{HOST}/{key_file}"
    confirm_public_key(location, key)

    base = comparison_base(key_file)
    urls = changed_urls(base)
    print(f"Found {len(urls)} changed URL(s) since {base[:12]}.", flush=True)
    for start in range(0, len(urls), BATCH_SIZE):
        batch = urls[start:start + BATCH_SIZE]
        payload = {"host": urlsplit(HOST).netloc, "key": key, "keyLocation": location, "urlList": batch}
        request = Request(ENDPOINT, data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json; charset=utf-8"})
        status = submit(request)
        print(f"Naver IndexNow HTTP {status} for {len(batch)} URL(s):", flush=True)
        print("\n".join(batch), flush=True)


if __name__ == "__main__":
    main()
