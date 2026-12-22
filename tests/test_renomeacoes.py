"""Testes da regra de renomeação do bruto da Receita Federal CNPJ."""

from __future__ import annotations

import pytest

from rfb_cnpj_fetcher.renomeacoes import renomear


@pytest.mark.parametrize(
    ("antigo", "esperado"),
    [
        (
            "rfb-cnpj/2023-05/empresas/Empresas0@20250520.zip",
            "rfb-cnpj/empresas/empresas_0_2023-05@20250520.zip",
        ),
        (
            "rfb-cnpj/2023-05/estabelecimentos/Estabelecimentos9@20250520.zip",
            "rfb-cnpj/estabelecimentos/estabelecimentos_9_2023-05@20250520.zip",
        ),
        (
            "rfb-cnpj/2024-01/socios/Socios3@20250520.zip",
            "rfb-cnpj/socios/socios_3_2024-01@20250520.zip",
        ),
        (
            "rfb-cnpj/2023-05/cnaes/Cnaes@20250520.zip",
            "rfb-cnpj/cnaes/cnaes_2023-05@20250520.zip",
        ),
        (
            "rfb-cnpj/2026-10/simples/Simples@20261013.zip",
            "rfb-cnpj/simples/simples_2026-10@20261013.zip",
        ),
        (
            "rfb-cnpj/2024-06/estabelecimentos/Estabelecimentos6-RF0819@20240610.zip",
            "rfb-cnpj/estabelecimentos/estabelecimentos_6-rf0819_2024-06@20240610.zip",
        ),
    ],
)
def test_renomear_e_idempotente(antigo: str, esperado: str) -> None:
    assert renomear(antigo) == esperado
    assert renomear(esperado) is None


@pytest.mark.parametrize(
    "caminho",
    [
        "rfb-cnpj/empresas/empresas_0_2026-10@20261013.zip",
        "rfb-cnpj/cnaes/cnaes_2026-12@20261213.zip",
        "outra/2023-05/cnaes/Cnaes@20250520.zip",
        "rfb-cnpj/2023-05",
    ],
)
def test_caminhos_inalterados_retornam_none(caminho: str) -> None:
    assert renomear(caminho) is None


@pytest.mark.parametrize(
    "invalido",
    [
        "rfb-cnpj/2023-05/cnaes/Cnaes0@20250520.zip",
        "rfb-cnpj/2023-05/empresas/Empresas@20250520.zip",
        "rfb-cnpj/2023-05/empresas/Socios0@20250520.zip",
        "rfb-cnpj/2023-05/desconhecido/X@20250520.zip",
        "rfb-cnpj/2023-05/Cnaes@20250520.zip",
    ],
)
def test_caminho_invalido_levanta_erro(invalido: str) -> None:
    with pytest.raises(ValueError):
        renomear(invalido)
