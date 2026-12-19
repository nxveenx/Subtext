import httpx
import pytest

from subtext.config import ProviderConfig, cloud_providers_in_use
from subtext.llm_router import LLMRouter, RouterError


def ok(text="hello"):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def make_router(handler, providers, clock=None):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    kwargs = {"clock": clock} if clock else {}
    return LLMRouter(providers, client=client, **kwargs)


def prov(name, key_env=None, local=False):
    return ProviderConfig(name=name, base_url=f"https://{name}.test/v1", model="m", api_key_env=key_env, local=local)


def test_falls_back_when_first_provider_rate_limited(monkeypatch):
    monkeypatch.setenv("A_KEY", "k1")
    monkeypatch.setenv("B_KEY", "k2")

    def handler(req):
        if req.url.host == "a.test":
            return httpx.Response(429, headers={"retry-after": "30"})
        return ok("from b")

    r = make_router(handler, [prov("a", "A_KEY"), prov("b", "B_KEY")])
    text, who = r.chat([{"role": "user", "content": "hi"}])
    assert (text, who) == ("from b", "b")


def test_rate_limited_provider_skipped_until_cooldown_ends(monkeypatch):
    monkeypatch.setenv("A_KEY", "k1")
    now = [0.0]
    calls = []

    def handler(req):
        calls.append(req.url.host)
        if req.url.host == "a.test" and now[0] < 30:
            return httpx.Response(429, headers={"retry-after": "30"})
        return ok(req.url.host)

    r = make_router(handler, [prov("a", "A_KEY"), prov("b")], clock=lambda: now[0])
    assert r.chat([])[1] == "b"
    calls.clear()
    assert r.chat([])[1] == "b"
    assert "a.test" not in calls  # still cooling down
    now[0] = 31
    assert r.chat([])[1] == "a"


def test_missing_key_is_skipped(monkeypatch):
    monkeypatch.delenv("A_KEY", raising=False)
    r = make_router(lambda req: ok("b"), [prov("a", "A_KEY"), prov("b")])
    assert r.chat([])[1] == "b"


def test_bad_key_disables_provider(monkeypatch):
    monkeypatch.setenv("A_KEY", "bad")
    calls = []

    def handler(req):
        calls.append(req.url.host)
        return httpx.Response(401) if req.url.host == "a.test" else ok()

    r = make_router(handler, [prov("a", "A_KEY"), prov("b")])
    r.chat([])
    calls.clear()
    r.chat([])
    assert calls == ["b.test"]


def test_all_fail_raises_with_reasons(monkeypatch):
    monkeypatch.setenv("A_KEY", "k")
    r = make_router(lambda req: httpx.Response(500), [prov("a", "A_KEY")])
    with pytest.raises(RouterError) as e:
        r.chat([])
    assert "a: HTTP 500" in str(e.value)


def test_network_error_falls_through(monkeypatch):
    def handler(req):
        if req.url.host == "a.test":
            raise httpx.ConnectError("down")
        return ok("b")

    r = make_router(handler, [prov("a"), prov("b")])
    assert r.chat([])[1] == "b"


def test_cloud_providers_in_use_ignores_local_and_keyless_missing(monkeypatch):
    monkeypatch.setenv("G_KEY", "x")
    monkeypatch.delenv("H_KEY", raising=False)
    ps = [prov("ollama", local=True), prov("groq", "G_KEY"), prov("hf", "H_KEY")]
    assert cloud_providers_in_use(ps) == ["groq"]
