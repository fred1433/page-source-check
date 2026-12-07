"""Where the pages come from: the live web (polite, read-only) or recorded excerpts."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

USER_AGENT = "page-source-check/0.1 (+https://github.com/fred1433/page-source-check)"


class SourceUnavailable(Exception):
    """A page could not be read: unreachable, refused, or not on file."""


def load_config(path):
    """Read sources.yaml. Only the small subset used there is understood:
    comments, `key: value` pairs and one level of nested mappings."""
    root, current = {}, None
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.split(" #", 1)[0].rstrip()
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, _, value = line.strip().partition(":")
            value = value.strip()
            if raw.startswith((" ", "\t")):
                if current is None:
                    raise ValueError("indented line without a parent key: " + raw.strip())
                current[key] = value
            elif value:
                root[key], current = value, None
            else:
                current = root[key] = {}
    return root


def local_date(read_at, tz):
    """Calendar date of a UTC timestamp in the given zone (America/Chicago here)."""
    moment = datetime.fromisoformat(read_at.replace("Z", "+00:00"))
    return moment.astimezone(ZoneInfo(tz)).date()


class LiveReader:
    """One request per URL per run, kept in memory and on disk. A 403 or 429
    stops all further reads on that host for the run; nothing is retried."""

    def __init__(self, cache_dir=None, timeout=20, pause=1.0):
        self.cache_dir, self.timeout, self.pause = cache_dir, timeout, pause
        self.memo, self.refused_hosts, self.read_at = {}, set(), {}

    def get(self, url):
        if url in self.memo:
            return self.memo[url]
        host = urllib.parse.urlsplit(url).hostname
        if host in self.refused_hosts:
            raise SourceUnavailable("not read: %s refused an earlier request in this run" % host)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                self.refused_hosts.add(host)
            raise SourceUnavailable("HTTP %d from %s" % (e.code, url)) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise SourceUnavailable("unreachable: %s (%s)" % (url, getattr(e, "reason", e))) from None
        finally:
            time.sleep(self.pause)
        self.read_at[url] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.memo[url] = body
        if self.cache_dir:
            os.makedirs(self.cache_dir, exist_ok=True)
            name = urllib.parse.quote(url, safe="") + ".html"
            with open(os.path.join(self.cache_dir, name), "w", encoding="utf-8") as f:
                f.write(body)
        return body


class RecordedReader:
    """Pages from a folder of recorded excerpts with an index.json:
    {url: {"file": name, "read_at": "...Z"}}. `overrides` maps a URL to another
    file (test scenarios); `unreachable` lists URLs that fail; `refused` lists
    URLs answered with a 429."""

    def __init__(self, folder, overrides=None, unreachable=(), refused=()):
        with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
            self.index = json.load(f)
        self.folder = folder
        self.overrides = overrides or {}
        self.unreachable, self.refused = set(unreachable), set(refused)
        self.refused_hosts, self.read_at, self.requests = set(), {}, []

    def get(self, url):
        host = urllib.parse.urlsplit(url).hostname
        if host in self.refused_hosts:
            raise SourceUnavailable("not read: %s refused an earlier request in this run" % host)
        self.requests.append(url)
        if url in self.refused:
            self.refused_hosts.add(host)
            raise SourceUnavailable("HTTP 429 from %s" % url)
        if url in self.unreachable:
            raise SourceUnavailable("unreachable: %s (connection timed out)" % url)
        if url in self.overrides:
            path, read_at = self.overrides[url]
        elif url in self.index:
            path = os.path.join(self.folder, self.index[url]["file"])
            read_at = self.index[url]["read_at"]
        else:
            raise SourceUnavailable("unreachable: %s (no recorded copy)" % url)
        self.read_at[url] = read_at
        with open(path, encoding="utf-8") as f:
            return f.read()
