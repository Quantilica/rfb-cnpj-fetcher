"""Prova de equivalência: o lake tem o mesmo conteúdo antes e depois do agrupamento.

``golden/lake_antes_do_agrupamento.json`` foi gerado pelo conversor de um Parquet
por ZIP (commit anterior à mudança). Aqui o conversor atual lê os mesmos brutos
e o retrato do lake, por dataset e período (linhas, colunas e tipos, conteúdo
ordenado), tem de ser idêntico.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("quantilica.analytics.lake")
pytest.importorskip("duckdb")

from rfb_cnpj_fetcher.lake import (
    SOURCE_ID,  # noqa: E402
    contrato,  # noqa: E402
    converter,  # noqa: E402
)

from .lake_fixtures import (  # noqa: E402
    GOLDEN,
    build_raw,
    contagem_de_arquivos,
    conversor_antigo,
    converter_com_o_antigo,
    snapshot,
)


def _golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def _viaje_json(obj: dict) -> dict:
    return json.loads(json.dumps(obj, ensure_ascii=False))


def _tipo_esperado_str(tipo: str) -> str:
    if tipo == "date":
        return "Date"
    if tipo == "bool":
        return "Boolean"
    if tipo.startswith("decimal("):
        inner = tipo.removeprefix("decimal(").removesuffix(")")
        p, s = (part.strip() for part in inner.split(","))
        return f"Decimal(precision={p}, scale={s})"
    return "String"


def _normalizar_celula(valor: str, tipo: str) -> str:
    if valor == "":
        return ""
    if tipo == "date":
        if valor in ("0", "00000000"):
            return ""
        return f"{valor[:4]}-{valor[4:6]}-{valor[6:8]}"
    if tipo == "bool":
        return "True" if valor == "S" else "False"
    if tipo.startswith("decimal("):
        return f"{Decimal(valor.replace(',', '.')):.2f}"
    return valor


def test_conteudo_do_lake_igual_ao_do_conversor_anterior(
    tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    src_antigo = conversor_antigo(tmp_path_factory.mktemp("equiv-antigo"))
    if src_antigo is None:
        pytest.skip("o commit do conversor antigo não existe neste clone")
    build_raw(tmp_path / "raw")
    erros = converter_com_o_antigo(src_antigo, tmp_path / "raw", tmp_path / "antigo")
    assert not erros
    res = converter.convert(tmp_path / "raw", tmp_path / "lake")
    assert not res.errors

    antigo = _viaje_json(snapshot(tmp_path / "antigo"))
    atual = _viaje_json(snapshot(tmp_path / "lake"))

    assert sorted(atual) == sorted(antigo)
    for dataset, esperado in antigo.items():
        fields = contrato(dataset).fields
        esperadas_cols = [[f.name, _tipo_esperado_str(f.tipo)] for f in fields] + [
            ["ano", "Int64"],
            ["mes", "String"],
        ]
        obtido = atual[dataset]
        assert obtido["colunas"] == esperadas_cols, dataset
        assert sorted(obtido["periodos"]) == sorted(esperado["periodos"]), dataset
        for periodo, dados in esperado["periodos"].items():
            lido = obtido["periodos"][periodo]
            idx_de = {col: i for i, (col, _t) in enumerate(dados["colunas"])}
            esperado_linhas = sorted(
                [
                    _normalizar_celula(row[idx_de[f.nome_na_fonte[0]]], f.tipo)
                    for f in fields
                ]
                for row in dados["conteudo"]
            )
            assert lido["linhas"] == dados["linhas"], (dataset, periodo)
            assert lido["colunas"] == [
                [f.name, _tipo_esperado_str(f.tipo)] for f in fields
            ], (dataset, periodo)
            assert lido["conteudo"] == esperado_linhas, (dataset, periodo)


def test_um_parquet_por_dataset_e_mes(tmp_path: Path) -> None:
    build_raw(tmp_path / "raw")
    res = converter.convert(tmp_path / "raw", tmp_path / "lake")
    assert not res.errors

    depois = contagem_de_arquivos(tmp_path / "lake")
    antes = _golden()["contagem_de_arquivos"]

    assert sorted(depois) == sorted(antes)
    for dataset, meses in depois.items():
        assert set(meses) == set(antes[dataset])
        assert set(meses.values()) == {1}, dataset
    # Antes: um Parquet por ZIP (13 nas fixtures). Depois: um por dataset e mês (8).
    assert sum(sum(m.values()) for m in antes.values()) == 13
    assert sum(sum(m.values()) for m in depois.values()) == 8
    nomes = sorted(p.name for p in (tmp_path / "lake" / SOURCE_ID).rglob("*.parquet"))
    assert nomes == [
        "cnaes_202609.parquet",
        "cnaes_202610.parquet",
        "empresas_202608.parquet",
        "empresas_202609.parquet",
        "empresas_202610.parquet",
        "estabelecimentos_202610.parquet",
        "simples_202610.parquet",
        "socios_202610.parquet",
    ]
