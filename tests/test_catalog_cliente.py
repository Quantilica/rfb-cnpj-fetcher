"""O cliente HTTP do catálogo é criado na primeira requisição e obedece o ambiente."""

from __future__ import annotations

import importlib
import sys

import httpx2
import pytest

from rfb_cnpj_fetcher import catalog


@pytest.fixture(autouse=True)
def _cliente_limpo():
    catalog._client.reset()
    yield
    catalog._client.reset()


def test_importar_o_modulo_nao_cria_cliente(monkeypatch):
    criados: list[object] = []
    original_init = catalog.HttpClient.__init__

    def espiao(self, *args, **kwargs):
        criados.append(self)
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(catalog.HttpClient, "__init__", espiao)
    try:
        importlib.reload(catalog)
        assert criados == []
        assert catalog._client._client is None
    finally:
        monkeypatch.undo()
        importlib.reload(catalog)


def test_cliente_nasce_na_primeira_utilizacao_e_e_reaproveitado():
    primeiro = catalog._client.resolve()
    assert catalog._client.resolve() is primeiro


def test_ambiente_quantilica_http_vale(monkeypatch):
    monkeypatch.setenv("QUANTILICA_HTTP_ATTEMPTS", "7")
    monkeypatch.setenv("QUANTILICA_HTTP_RETRY_DELAY", "0.25")
    monkeypatch.setenv("QUANTILICA_SSL_VERIFY", "0")
    monkeypatch.delenv("QUANTILICA_CA_BUNDLE", raising=False)
    monkeypatch.delenv("QUANTILICA_HTTP_TIMEOUT", raising=False)
    cliente = catalog._client.resolve()
    assert cliente.attempts == 7
    assert cliente.retry_base_delay == 0.25
    assert cliente.verify is False
    assert cliente.emulate_browser is True
    assert cliente.timeout == 60.0  # prazo próprio do módulo sem a variável


def test_prazo_vem_do_ambiente_quando_definido(monkeypatch):
    monkeypatch.setenv("QUANTILICA_HTTP_TIMEOUT", "99")
    assert catalog._client.resolve().timeout == 99


def test_sem_o_host_instalado_cai_no_plano_b_do_core(monkeypatch):
    monkeypatch.setitem(sys.modules, "quantilica.cli.sdk", None)
    monkeypatch.setenv("QUANTILICA_SSL_VERIFY", "0")
    monkeypatch.delenv("QUANTILICA_CA_BUNDLE", raising=False)
    cliente = catalog._client.resolve()
    assert cliente.verify is False
    assert cliente.emulate_browser is True


def test_requisicao_passa_pelo_cliente_criado_tardiamente(monkeypatch):
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=b"ok")

    cliente = catalog._client.resolve()
    cliente.transport = httpx2.MockTransport(handler)
    res = catalog._client.get("https://arquivos.receitafederal.gov.br/")
    assert res.status_code == 200
