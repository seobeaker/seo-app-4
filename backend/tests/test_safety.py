import httpx
import pytest

from app.core.fetcher import FetchError, fetch_html
from app.core.safety import UnsafeURL, check_url_shape, check_url_target


@pytest.mark.parametrize("url", ["ftp://x.com", "javascript:alert(1)", "https://", "https://u:p@x.com/"])
def test_bad_shapes(url):
    with pytest.raises(UnsafeURL):
        check_url_shape(url)


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://10.0.0.5/", "http://192.168.1.1/admin",
                                 "http://169.254.169.254/latest/meta-data", "http://localhost:8080/", "http://[::1]/",
                                 "http://router.local/"])
async def test_private_targets_blocked(url):
    with pytest.raises(UnsafeURL):
        await check_url_target(url)


async def test_redirect_to_private_address_blocked(settings):
    def handler(req: httpx.Request):
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(FetchError) as e:
            await fetch_html("https://93.184.215.14/page", settings, http)
    assert e.value.code == "unsafe_url"


@pytest.mark.parametrize("status,code", [(403, "blocked"), (404, "not_found"), (500, "http_error")])
async def test_status_errors_are_plain(settings, status, code):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(status))) as http:
        with pytest.raises(FetchError) as e:
            await fetch_html("https://93.184.215.14/", settings, http)
    assert e.value.code == code and e.value.message


async def test_not_html(settings):
    t = httpx.MockTransport(lambda r: httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF"))
    async with httpx.AsyncClient(transport=t) as http:
        with pytest.raises(FetchError) as e:
            await fetch_html("https://93.184.215.14/a.pdf", settings, http)
    assert e.value.code == "not_html"
