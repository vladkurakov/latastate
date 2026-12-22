import html
import re
import time
import urllib.error
import urllib.request

from . import SourceError

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "uk",
}


class PageGone(SourceError):
    pass


def download(url: str) -> str:
    for attempt in range(3):
        time.sleep(1.5 + attempt * 10)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=_HEADERS), timeout=40) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}"
            if error.code in (404, 410):
                raise PageGone(problem) from None
            if error.code < 500 and error.code != 429:
                break
        except OSError as error:
            problem = str(error)
    raise SourceError(problem)


def plain(markup: str) -> str:
    """The text of an HTML fragment, one line per <br> or paragraph."""
    text = re.sub(r"<br[^>]*>|</p>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", text)).strip()
