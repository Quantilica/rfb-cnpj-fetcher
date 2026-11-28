"""Tests for rfb_cnpj_fetcher.catalog — HTTP mocked with `unittest.mock`."""

from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import pytest

from rfb_cnpj_fetcher import catalog
from rfb_cnpj_fetcher.catalog import (
    DAV_FILES_BASE_URL,
    DEFAULT_SHARE_TOKEN,
    SHARE_TOKEN_ENV_VAR,
    get_auth_headers,
    get_share_token,
    list_competencias,
    list_files,
)

_INDEX_XML = """\
<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:">
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-06/</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2024-12/</d:href></d:response>
</d:multistatus>
"""

_COMP_XML = """\
<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:">
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/Empresas0.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/Empresas1.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/Socios0.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/Simples.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/Cnaes.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2025-07/Municipios.zip</d:href></d:response>
</d:multistatus>
"""


def _mock_response(content: bytes | str, status_code: int = 207) -> MagicMock:
    resp = MagicMock()
    resp.content = content.encode("utf-8") if isinstance(content, str) else content
    resp.status_code = status_code
    return resp


def test_get_share_token():
    """Share token is extracted from redirect URL."""
    mock_res = MagicMock()
    mock_res.url = "https://arquivos.receitafederal.gov.br/index.php/s/TESTTOKEN123"
    with patch("rfb_cnpj_fetcher.catalog._client.get", return_value=mock_res):
        token = get_share_token(force_refresh=True)
        headers = get_auth_headers()
    assert token == "TESTTOKEN123"
    assert "Authorization" in headers
    assert headers["Authorization"].startswith("Basic ")


def test_get_share_token_env_var_takes_precedence_without_request():
    """Env var is used directly, with no request to the landing page."""
    mock_res = MagicMock()
    with (
        patch.dict("os.environ", {SHARE_TOKEN_ENV_VAR: "ENVTOKEN"}, clear=False),
        patch(
            "rfb_cnpj_fetcher.catalog._client.get", return_value=mock_res
        ) as mock_get,
    ):
        token = get_share_token(force_refresh=True)
    assert token == "ENVTOKEN"
    mock_get.assert_not_called()


def test_get_share_token_empty_env_var_ignored():
    """An empty env var does not shadow the redirect discovery."""
    mock_res = MagicMock()
    mock_res.url = "https://arquivos.receitafederal.gov.br/index.php/s/REDIRECTTOKEN"
    with (
        patch.dict("os.environ", {SHARE_TOKEN_ENV_VAR: "   "}, clear=False),
        patch("rfb_cnpj_fetcher.catalog._client.get", return_value=mock_res),
    ):
        token = get_share_token(force_refresh=True)
    assert token == "REDIRECTTOKEN"


def test_get_share_token_empty_landing_falls_back(caplog):
    """Landing page 200 with empty body (no redirect) triggers the fallback."""
    mock_res = MagicMock()
    mock_res.url = "https://arquivos.receitafederal.gov.br/"
    with (
        patch("rfb_cnpj_fetcher.catalog._client.get", return_value=mock_res),
        caplog.at_level(logging.WARNING),
    ):
        token = get_share_token(force_refresh=True)
    assert token == DEFAULT_SHARE_TOKEN
    assert any("fallback" in rec.message.lower() for rec in caplog.records)


def test_get_share_token_network_error_falls_back(caplog):
    """Landing page network failure falls back to DEFAULT_SHARE_TOKEN."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog._client.get",
            side_effect=ConnectionError("portal off"),
        ),
        caplog.at_level(logging.WARNING),
    ):
        token = get_share_token(force_refresh=True)
    assert token == DEFAULT_SHARE_TOKEN
    assert any("fallback" in rec.message.lower() for rec in caplog.records)


def test_get_share_token_force_refresh_still_prefers_env_var():
    """force_refresh re-runs resolution, but the env var keeps precedence."""
    mock_res = MagicMock()
    mock_res.url = "https://arquivos.receitafederal.gov.br/index.php/s/REDIRECTTOKEN"
    with (
        patch.dict("os.environ", {SHARE_TOKEN_ENV_VAR: "ENVTOKEN2"}, clear=False),
        patch("rfb_cnpj_fetcher.catalog._client.get", return_value=mock_res),
    ):
        token = get_share_token(force_refresh=True)
    assert token == "ENVTOKEN2"


def test_propfind_final_401_raises_clear_error_after_refresh():
    """A second 401 after token refresh fails with a clear error, not a loop."""
    res_401 = _mock_response(b"", status_code=401)
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="STALETOKEN",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            side_effect=[res_401, res_401],
        ) as mock_req,
        pytest.raises(RuntimeError, match="401") as excinfo,
    ):
        list_competencias()
    assert mock_req.call_count == 2  # tentativa única de refresh, sem loop
    assert SHARE_TOKEN_ENV_VAR in str(excinfo.value)


@pytest.fixture
def no_retry_delay(monkeypatch):
    monkeypatch.setattr("rfb_cnpj_fetcher.catalog.PROPFIND_RETRY_DELAY", 0.0)


def test_propfind_empty_200_exhausts_retries(no_retry_delay):
    """200 com corpo vazio nas 3 tentativas levanta RuntimeError claro."""
    empty = _mock_response(b"", status_code=200)
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=empty,
        ) as mock_req,
        pytest.raises(RuntimeError, match="HTTP 200 e corpo vazio/não-XML"),
    ):
        list_competencias()
    assert mock_req.call_count == 3


def test_propfind_empty_200_then_valid_207_succeeds(no_retry_delay):
    """Uma resposta vazia seguida de 207 válido recupera por retry."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            side_effect=[
                _mock_response(b"", status_code=200),
                _mock_response(_INDEX_XML),
            ],
        ) as mock_req,
    ):
        comps = list_competencias()
    assert comps == ["2025-07", "2025-06", "2024-12"]
    assert mock_req.call_count == 2


def test_propfind_valid_207_single_request(no_retry_delay):
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_INDEX_XML),
        ) as mock_req,
    ):
        list_competencias()
    assert mock_req.call_count == 1


def test_list_competencias_sorted_desc():
    """Competências are returned newest-first."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_INDEX_XML),
        ),
    ):
        comps = list_competencias()
    assert comps == ["2025-07", "2025-06", "2024-12"]


def test_list_competencias_ignores_non_date_links():
    """Parent directory links are not returned."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_INDEX_XML),
        ),
    ):
        comps = list_competencias()
    assert all(len(c) == 7 for c in comps)  # YYYY-MM


def test_list_files_multi_part_group():
    """Multi-part groups (Empresas0, Empresas1) are both discovered."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TESTTOKEN",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_COMP_XML),
        ),
    ):
        entries = list_files("2025-07")
    groups = [e["group"] for e in entries]
    assert groups.count("empresas") == 2


def test_list_files_all_known_groups_present():
    """Every group with a matching filename is returned."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TESTTOKEN",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_COMP_XML),
        ),
    ):
        entries = list_files("2025-07")
    groups = {e["group"] for e in entries}
    assert {"empresas", "socios", "simples", "cnaes", "municipios"} <= groups


def test_list_files_filtered_by_single_group():
    """Filtering by group returns only matching entries."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TESTTOKEN",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_COMP_XML),
        ),
    ):
        entries = list_files("2025-07", groups=["simples"])
    assert len(entries) == 1
    assert entries[0]["group"] == "simples"
    assert entries[0]["filename"] == "Simples.zip"
    assert entries[0]["competencia"] == "2025-07"
    expected_url = (
        f"{DAV_FILES_BASE_URL}TESTTOKEN/Dados/Cadastros/CNPJ/2025-07/Simples.zip"
    )
    assert entries[0]["url"] == expected_url


def test_list_files_filtered_by_multiple_groups():
    """Filtering by multiple groups returns all matching entries."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TESTTOKEN",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_COMP_XML),
        ),
    ):
        entries = list_files("2025-07", groups=["socios", "cnaes"])
    groups = {e["group"] for e in entries}
    assert groups == {"socios", "cnaes"}


def test_list_files_url_construction():
    """Entry URLs are fully qualified and use the auth-free dav/files endpoint."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TESTTOKEN",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_COMP_XML),
        ),
    ):
        entries = list_files("2025-07", groups=["cnaes"])
    assert entries[0]["url"].startswith("https://")
    assert entries[0]["url"].endswith("Cnaes.zip")
    assert "/public.php/dav/files/TESTTOKEN/" in entries[0]["url"]


def test_list_files_url_embeds_token_not_webdav():
    """Download URLs carry the token in the path (no Basic auth needed)."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TOKEN42",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_COMP_XML),
        ),
    ):
        entries = list_files("2025-07", groups=["empresas"])
    urls = [e["url"] for e in entries]
    assert urls, "esperava ao menos um arquivo de empresas"
    for url in urls:
        assert f"{DAV_FILES_BASE_URL}TOKEN42/Dados/Cadastros/CNPJ/2025-07/" in url
        assert "/public.php/webdav/" not in url


_REPAIRED_XML = """\
<?xml version="1.0"?>
<d:multistatus xmlns:d="DAV:">
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2023-08/</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2023-08/Estabelecimentos6.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2023-08/Estabelecimentos6-RF0819000032530.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2023-08/Socios7-RF0819000032530.zip</d:href></d:response>
<d:response><d:href>/public.php/webdav/Dados/Cadastros/CNPJ/2023-08/Socios7.zip</d:href></d:response>
</d:multistatus>
"""


def test_list_files_prefers_repaired_file_with_ticket_suffix():
    """Arquivos com sufixo de reparo/chamado (-RF...) substituem arquivos truncados."""
    with (
        patch(
            "rfb_cnpj_fetcher.catalog.get_auth_headers",
            return_value={"Authorization": "Basic TEST"},
        ),
        patch(
            "rfb_cnpj_fetcher.catalog.get_share_token",
            return_value="TOKEN42",
        ),
        patch(
            "rfb_cnpj_fetcher.catalog._client.request",
            return_value=_mock_response(_REPAIRED_XML),
        ),
    ):
        entries = list_files("2023-08")

    filenames = [e["filename"] for e in entries]
    assert sorted(filenames) == ["Estabelecimentos6.zip", "Socios7.zip"]

    est6 = next(e for e in entries if e["filename"] == "Estabelecimentos6.zip")
    assert "Estabelecimentos6-RF0819000032530.zip" in est6["url"]
    assert est6["group"] == "estabelecimentos"

    soc7 = next(e for e in entries if e["filename"] == "Socios7.zip")
    assert "Socios7-RF0819000032530.zip" in soc7["url"]
    assert soc7["group"] == "socios"


# --- Completude da competência mais recente ---------------------------------


def _entries(competencia: str, names: list[str]) -> list[catalog.FileEntry]:
    out = []
    for name in names:
        group = next(g for g, pat in catalog._GROUP_PATTERNS.items() if pat.match(name))
        out.append(
            catalog.FileEntry(
                group=group,
                filename=name,
                url=f"https://x/{competencia}/{name}",
                competencia=competencia,
            )
        )
    return out


def _todos() -> list[str]:
    return [n for names in catalog.EXPECTED_FILES.values() for n in names]


@pytest.fixture
def fonte(monkeypatch: pytest.MonkeyPatch):
    """Fonte simulada: ``{competência: [nomes]}``; sem rede."""
    comps: dict[str, list[str]] = {}
    monkeypatch.setattr(
        catalog, "list_competencias", lambda: sorted(comps, reverse=True)
    )
    monkeypatch.setattr(
        catalog,
        "list_files",
        lambda competencia, groups=None: _entries(competencia, comps[competencia]),
    )
    catalog._get_latest_entries.cache_clear()
    yield comps
    catalog._get_latest_entries.cache_clear()


def test_arquivos_esperados_sao_37_e_casam_os_padroes() -> None:
    assert catalog.EXPECTED_FILE_COUNT == 37
    assert len(_todos()) == catalog.EXPECTED_FILE_COUNT
    assert set(catalog.EXPECTED_FILES) == set(catalog.GROUPS)
    for group, names in catalog.EXPECTED_FILES.items():
        assert all(catalog._GROUP_PATTERNS[group].match(n) for n in names)
    assert "Socios9.zip" in catalog.EXPECTED_FILES["socios"]
    assert catalog.EXPECTED_FILES["simples"] == ("Simples.zip",)


def test_missing_files_diz_o_que_falta() -> None:
    entries = _entries("2026-11", [n for n in _todos() if n != "Socios3.zip"])
    assert catalog.missing_files(entries) == ["Socios3.zip"]
    assert catalog.missing_files(_entries("2026-11", _todos())) == []
    assert len(catalog.missing_files([])) == 37


def test_competencia_completa_nao_avisa(fonte, caplog) -> None:
    fonte["2026-11"] = _todos()
    fonte["2026-10"] = _todos()
    with caplog.at_level(logging.WARNING):
        datasets = catalog.list_datasets()
    assert len(datasets) == 37
    assert {d["competencia"] for d in datasets} == {"2026-11"}
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_competencia_vazia_recua_para_a_anterior_completa(fonte, caplog) -> None:
    fonte["2026-11"] = []
    fonte["2026-10"] = _todos()
    with caplog.at_level(logging.WARNING):
        datasets = catalog.list_datasets()
    assert len(datasets) == 37
    assert {(d["year"], d["month"]) for d in datasets} == {(2026, 10)}
    msgs = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("2026-11" in m and "sem nenhum arquivo" in m for m in msgs)
    assert any("usando a anterior completa (2026-10)" in m for m in msgs)


def test_competencia_incompleta_avisa_o_que_falta_e_entrega_o_que_ha(
    fonte, caplog
) -> None:
    fonte["2026-11"] = [n for n in _todos() if not n.startswith("Estabelecimentos")]
    fonte["2026-10"] = _todos()
    with caplog.at_level(logging.WARNING):
        datasets = catalog.list_datasets()
    assert len(datasets) == 27
    assert {d["competencia"] for d in datasets} == {"2026-11"}
    (aviso,) = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert "2026-11 incompleta" in aviso and "10 de 37 faltam" in aviso
    assert "Estabelecimentos0.zip" in aviso and "Estabelecimentos9.zip" in aviso


def test_recua_ate_achar_completa_e_cai_na_parcial_se_nao_houver(fonte, caplog) -> None:
    fonte["2026-11"] = []
    fonte["2026-10"] = []
    fonte["2026-09"] = _todos()
    assert len(catalog.list_datasets()) == 37
    catalog._get_latest_entries.cache_clear()
    fonte["2026-09"] = ["Simples.zip"]
    with caplog.at_level(logging.WARNING):
        datasets = catalog.list_datasets()
    assert [d["filename"] for d in datasets] == ["Simples.zip"]
    msgs = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("Nenhuma competência completa" in m and "2026-09" in m for m in msgs)


def test_nenhuma_competencia_com_arquivo_e_erro_nao_lista_vazia(fonte) -> None:
    for comp in ("2026-11", "2026-10", "2026-09", "2026-08"):
        fonte[comp] = []
    with pytest.raises(RuntimeError, match="2026-11, 2026-10, 2026-09"):
        catalog.list_datasets()
