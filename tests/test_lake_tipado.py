"""Testes do Parquet tipado do lake de CNPJ (contratos de colunas)."""

from __future__ import annotations

import json
import zipfile
from datetime import date
from decimal import Decimal
from importlib import resources
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

pytest.importorskip("quantilica.analytics.lake")
pytest.importorskip("duckdb")

from quantilica.analytics.lake import check_dataset  # noqa: E402
from quantilica.analytics.lake_nomes import (  # noqa: E402
    PREFIXOS_CRIPTICOS,
    nome_conforma,
    tipo_logico_de_arrow,
    tipos_logicos_esperados,
)
from quantilica.analytics.schema import DataContract  # noqa: E402

from rfb_cnpj_fetcher import lake as lake_mod  # noqa: E402
from rfb_cnpj_fetcher.lake import (  # noqa: E402
    CONTRACT_SUFFIX,
    CONTRACTS_DIR,
    CONTRACTS_PACKAGE,
    SOURCE_ID,
    contrato,
    converter,
)
from rfb_cnpj_fetcher.reader import LAYOUTS  # noqa: E402


def _write_zip(path: Path, lines: list[str], member: str = "K3241.DATA") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, "\n".join(lines).encode("latin-1"))
    return path


def _row(*campos: str) -> str:
    return ";".join(f'"{c}"' for c in campos)


def test_todos_os_contratos_validos_e_empacotados() -> None:
    pasta = resources.files(CONTRACTS_PACKAGE) / CONTRACTS_DIR
    ids = {
        p.name.removesuffix(CONTRACT_SUFFIX)
        for p in pasta.iterdir()
        if p.name.endswith(CONTRACT_SUFFIX)
    }
    assert ids == set(LAYOUTS)
    assert set(converter.datasets()) == ids
    for dataset_id in sorted(ids):
        texto = (pasta / f"{dataset_id}{CONTRACT_SUFFIX}").read_text(encoding="utf-8")
        parsed = DataContract.from_toml(texto)
        assert parsed.check_definition() is None, dataset_id
        assert parsed.dataset_id == dataset_id
        assert parsed.version == 2
        assert contrato(dataset_id).sha256() == parsed.sha256()
    with pytest.raises(FileNotFoundError):
        contrato("nao-existe")


def test_colunas_conformes_com_descricoes_e_unidades() -> None:
    for dataset_id in sorted(LAYOUTS):
        campos = contrato(dataset_id).fields
        assert len(campos) == len(LAYOUTS[dataset_id]), dataset_id
        for f in campos:
            assert f.description and f.description.endswith("."), (dataset_id, f.name)
            assert nome_conforma(f.name), (dataset_id, f.name)
            assert not f.name.startswith(tuple(PREFIXOS_CRIPTICOS)), (
                dataset_id,
                f.name,
            )
            assert f.nome_na_fonte, (dataset_id, f.name)
            if f.tipo.startswith("decimal"):
                assert f.separador_decimal == ",", (dataset_id, f.name)
                assert f.unidade == "R$", (dataset_id, f.name)


def test_tipos_e_valores_empresas_e_simples(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    _write_zip(
        raw / "2026-10" / "empresas" / "Empresas0@20261012.zip",
        [
            _row("00000001", "ALPHA LTDA", "2062", "49", "1234567,89", "01", ""),
            _row("00000002", "BETA SA", "2046", "10", "", "05", "UNIAO"),
        ],
    )
    _write_zip(
        raw / "2026-10" / "simples" / "Simples@20261012.zip",
        [
            _row("00000001", "S", "20200101", "00000000", "N", "0", ""),
            _row("00000002", "", "", "20240520", "S", "20220315", "00000000"),
        ],
    )

    res = converter.convert(raw, lake)
    assert res.errors == [] and res.converted == 2

    [emp_pq] = sorted((lake / SOURCE_ID / "empresas").rglob("*.parquet"))
    emp_schema = pq.read_schema(emp_pq)
    assert str(emp_schema.field("valor_capital_social").type) == "decimal128(20, 2)"
    assert emp_schema.names == [
        "cnpj_basico",
        "razao_social",
        "codigo_natureza_juridica",
        "codigo_qualificacao_responsavel",
        "valor_capital_social",
        "codigo_porte_empresa",
        "ente_federativo_responsavel",
        "_origem",
    ]
    emp_rows = pq.read_table(emp_pq).to_pylist()
    assert emp_rows[0]["valor_capital_social"] == Decimal("1234567.89")
    assert emp_rows[1]["valor_capital_social"] is None
    assert emp_rows[0]["cnpj_basico"] == "00000001"
    assert check_dataset(lake / SOURCE_ID / "empresas") == []

    [sim_pq] = sorted((lake / SOURCE_ID / "simples").rglob("*.parquet"))
    sim_schema = pq.read_schema(sim_pq)
    assert str(sim_schema.field("opcao_simples").type) == "bool"
    assert str(sim_schema.field("opcao_mei").type) == "bool"
    assert str(sim_schema.field("data_opcao_simples").type) == "date32[day]"
    for field in sim_schema:
        assert not pa.types.is_large_string(field.type), field.name
        assert not pa.types.is_null(field.type), field.name
        if field.name != "_origem":
            esperado = tipos_logicos_esperados(field.name)
            if esperado is not None:
                assert tipo_logico_de_arrow(str(field.type)) in esperado, field.name
    sim_rows = pq.read_table(sim_pq).to_pylist()
    assert sim_rows[0]["opcao_simples"] is True
    assert sim_rows[0]["opcao_mei"] is False
    assert sim_rows[0]["data_opcao_simples"] == date(2020, 1, 1)
    assert sim_rows[0]["data_exclusao_simples"] is None
    assert sim_rows[0]["data_opcao_mei"] is None
    assert sim_rows[1]["opcao_simples"] is None
    assert sim_rows[1]["data_exclusao_simples"] == date(2024, 5, 20)
    assert sim_rows[1]["opcao_mei"] is True
    assert check_dataset(lake / SOURCE_ID / "simples") == []


def test_rodape_registra_esquema_contrato_e_descritor(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    _write_zip(
        raw / "2026-10" / "empresas" / "Empresas0@20261012.zip",
        [_row("00000001", "ALPHA", "2062", "49", "100,00", "01", "")],
    )
    assert converter.convert(raw, lake).errors == []
    [parquet] = sorted((lake / SOURCE_ID / "empresas").rglob("*.parquet"))
    meta = {
        k.decode(): v.decode()
        for k, v in (pq.read_schema(parquet).metadata or {}).items()
    }
    assert meta["quantilica.schema_version"] == "2"
    assert meta["quantilica.contract.id"] == "empresas"
    assert meta["quantilica.contract.sha256"] == contrato("empresas").sha256()
    assert meta["quantilica.source_id"] == SOURCE_ID
    membros = json.loads(meta["quantilica.members"])
    assert membros["Empresas0"]["contract_version"] == 2
    assert not membros["Empresas0"].get("cast_nulls")
    descritor = json.loads(
        (lake / SOURCE_ID / "empresas" / "_dataset.json").read_text(encoding="utf-8")
    )
    assert descritor["schema_version"] == 2
    assert descritor["contract_id"] == "empresas"
    assert descritor["contract_version"] == 2
    assert descritor["partition_keys"] == ["ano", "mes"]


def test_data_invalida_falha_com_coluna_e_exemplo(tmp_path: Path) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    _write_zip(
        raw / "2026-10" / "socios" / "Socios0@20261012.zip",
        [
            _row(
                "00000001",
                "2",
                "FULANO",
                "***123456**",
                "49",
                "20250231",
                "",
                "",
                "",
                "00",
                "5",
            )
        ],
    )
    res = converter.convert(raw, lake)
    assert res.converted == 0
    [erro] = res.errors
    assert "data_entrada_sociedade" in erro and "20250231" in erro
    assert not list((lake / SOURCE_ID / "socios").rglob("*.parquet"))


def test_contrato_editado_reconverte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw, lake = tmp_path / "raw", tmp_path / "lake"
    _write_zip(
        raw / "2026-10" / "cnaes" / "Cnaes@20261012.zip",
        [_row("6201500", "SOFTWARE")],
    )
    assert converter.convert(raw, lake).converted == 1
    assert converter.convert(raw, lake).skipped == 1

    editado = DataContract.from_toml(
        contrato("cnaes")
        .to_toml()
        .replace("contract_version = 2", "contract_version = 3")
    )
    monkeypatch.setattr(lake_mod, "contrato", lambda _id: editado)
    refeito = converter.convert(raw, lake)
    assert (refeito.converted, refeito.skipped, refeito.errors) == (1, 0, [])
