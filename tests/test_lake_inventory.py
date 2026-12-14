"""``LakeConverter.inventory``: o vencedor de cada parte e o que sobra (gêmeo, superado)."""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq
import pytest

pytest.importorskip("quantilica.analytics.lake")
pytest.importorskip("duckdb")

from quantilica.analytics import lake_audit  # noqa: E402
from quantilica.analytics.lake import META_MEMBERS  # noqa: E402
from quantilica.core.lake import Planned, converter_inventory  # noqa: E402

from rfb_cnpj_fetcher.lake import SOURCE_ID, converter  # noqa: E402

from .lake_fixtures import build_raw  # noqa: E402

_ANTIGO = re.compile(
    r"^(?P<comp>\d{4}-\d{2})/(?P<ds>[^/]+)/(?P<nome>[A-Za-z]+)(?P<n>\d*)@(?P<carimbo>\d+)\.zip$"
)


def _novo(raiz: Path, antigo: Path) -> Path:
    """Caminho do mesmo ZIP no layout novo: ``<dataset>/<slug>_<AAAA-MM>@<carimbo>.zip``."""
    m = _ANTIGO.match(antigo.relative_to(raiz).as_posix())
    assert m, antigo
    slug = m["nome"].lower() + (f"_{m['n']}" if m["n"] else "")
    return raiz / m["ds"] / f"{slug}_{m['comp']}@{m['carimbo']}.zip"


def _para_o_layout_novo(
    raiz: Path, caminhos: list[Path], *, copiar: bool
) -> list[Path]:
    novos = []
    for antigo in caminhos:
        novo = _novo(raiz, antigo)
        novo.parent.mkdir(parents=True, exist_ok=True)
        (shutil.copy if copiar else shutil.move)(antigo, novo)
        novos.append(novo)
    return novos


def _por_caminho(plano: list[Planned]) -> dict[Path, Planned]:
    assert len({p.path for p in plano}) == len(plano), "arquivo listado duas vezes"
    return {p.path: p for p in plano}


def _membros(path: Path) -> dict:
    return json.loads(pq.ParquetFile(path).metadata.metadata[META_MEMBERS.encode()])


@pytest.fixture
def bruto(tmp_path: Path) -> tuple[Path, list[Path]]:
    raiz = tmp_path / "raw"
    return raiz, build_raw(raiz)


def test_so_layout_antigo_todo_arquivo_espera_parquet(
    bruto: tuple[Path, list[Path]],
) -> None:
    raiz, antigos = bruto

    plano = _por_caminho(converter.inventory(raiz))

    assert set(plano) == set(antigos)
    assert all(p.skip_reason is None for p in plano.values())
    assert {p.dataset for p in plano.values()} == {
        "empresas",
        "estabelecimentos",
        "socios",
        "simples",
        "cnaes",
    }


def test_so_layout_novo_todo_arquivo_espera_parquet(
    bruto: tuple[Path, list[Path]],
) -> None:
    raiz, antigos = bruto
    novos = _para_o_layout_novo(raiz, antigos, copiar=False)

    plano = _por_caminho(converter.inventory(raiz))

    assert set(plano) == set(novos)
    assert all(p.skip_reason is None for p in plano.values())


def test_os_dois_layouts_do_mesmo_mes_o_novo_vence_e_o_antigo_e_gemeo(
    bruto: tuple[Path, list[Path]],
) -> None:
    raiz, antigos = bruto
    outubro = [p for p in antigos if "/2026-10/" in p.as_posix()]
    novos = _para_o_layout_novo(raiz, outubro, copiar=True)

    plano = _por_caminho(converter.inventory(raiz))

    assert set(plano) == set(antigos) | set(novos)
    for novo in novos:
        assert plano[novo].skip_reason is None
    for antigo in outubro:
        assert plano[antigo].skip_reason == "gemeo"
    # Os meses que só têm o layout antigo seguem esperando Parquet.
    restantes = [p for p in antigos if p not in outubro]
    assert all(plano[p].skip_reason is None for p in restantes)
    assert Counter(p.skip_reason for p in plano.values())["gemeo"] == len(outubro)


def test_carimbo_mais_antigo_e_superado_mesmo_no_layout_novo(
    bruto: tuple[Path, list[Path]],
) -> None:
    raiz, antigos = bruto
    antigo = raiz / "2026-10/empresas/Empresas0@20261012.zip"
    velho = raiz / "empresas" / "empresas_0_2026-10@20261001.zip"
    velho.parent.mkdir(parents=True)
    shutil.copy(antigo, velho)

    plano = _por_caminho(converter.inventory(raiz))

    assert plano[antigo].skip_reason is None  # carimbo mais novo vence o layout
    assert plano[velho].skip_reason == "superado"


def test_mesmo_conteudo_com_carimbo_diferente_e_gemeo_se_o_manifesto_diz(
    bruto: tuple[Path, list[Path]],
) -> None:
    raiz, _ = bruto
    antigo = raiz / "2026-10/empresas/Empresas0@20261012.zip"
    copia = raiz / "empresas" / "empresas_0_2026-10@20261013.zip"
    copia.parent.mkdir(parents=True)
    shutil.copy(antigo, copia)
    sha = "ab" * 32
    for zip_path in (antigo, copia):
        zip_path.with_name(zip_path.name + ".manifest.json").write_text(
            json.dumps({"size_bytes": zip_path.stat().st_size, "sha256": sha})
        )

    plano = _por_caminho(converter.inventory(raiz))

    assert plano[copia].skip_reason is None
    assert plano[antigo].skip_reason == "gemeo"


def test_correcao_de_parte_nao_e_gemea_do_original(tmp_path: Path) -> None:
    pasta = tmp_path / "raw" / "2026-10" / "estabelecimentos"
    pasta.mkdir(parents=True)
    for nome in (
        "Estabelecimentos6@20261012.zip",
        "Estabelecimentos6-RF1@20261012.zip",
    ):
        with zipfile.ZipFile(pasta / nome, "w") as arquivo:
            arquivo.writestr("K3241.K03200Y0.D60911.ESTABELE", b'"1"')

    plano = converter.inventory(tmp_path / "raw")

    assert [p.skip_reason for p in plano] == [None, None]


def test_competencia_ilegivel_e_lacuna_e_o_que_nao_e_dataset_nao_entra(
    bruto: tuple[Path, list[Path]],
) -> None:
    raiz, antigos = bruto
    sem_competencia = raiz / "empresas" / "Empresas0.zip"
    sem_competencia.parent.mkdir(exist_ok=True)
    shutil.copy(antigos[0], sem_competencia)
    (raiz / "leia-me.zip").write_bytes(b"x")
    (raiz / "empresas" / "empresas_0_2026-10@20261012.zip.manifest.json").write_text(
        "{}"
    )

    plano = _por_caminho(converter.inventory(raiz))

    assert plano[sem_competencia].skip_reason is None
    assert plano[sem_competencia].dataset == "empresas"
    assert raiz / "leia-me.zip" not in plano
    assert not any(p.name.endswith(".manifest.json") for p in plano)


def test_pasta_inexistente_nao_tem_inventario(tmp_path: Path) -> None:
    assert converter.inventory(tmp_path / "nao-existe") == []
    assert converter_inventory(converter, tmp_path / "nao-existe") == []


def test_o_vencedor_do_inventario_e_o_que_o_conversor_escreve(
    bruto: tuple[Path, list[Path]], tmp_path: Path
) -> None:
    raiz, antigos = bruto
    outubro = [p for p in antigos if "/2026-10/" in p.as_posix()]
    _para_o_layout_novo(raiz, outubro, copiar=True)
    lake = tmp_path / "lake"

    res = converter.convert(raiz, lake)

    assert not res.errors
    escritos = {
        parquet.parent.parent.parent.name: _membros(parquet)
        for parquet in (lake / SOURCE_ID).rglob("*_202610.parquet")
    }
    origens = {
        entrada["origin_file"]
        for membros in escritos.values()
        for entrada in membros.values()
    }
    vencedores = {
        p.path.name for p in converter.inventory(raiz) if p.skip_reason is None
    }
    assert origens <= vencedores
    assert all(re.match(r"^[a-z]+(_\d)?_2026-10@", nome) for nome in origens)


def test_auditoria_com_o_inventario_nao_acusa_gemeo_como_sem_parquet(
    bruto: tuple[Path, list[Path]], tmp_path: Path
) -> None:
    raiz, antigos = bruto
    outubro = [p for p in antigos if "/2026-10/" in p.as_posix()]
    entrada = tmp_path / "entrada"
    shutil.copytree(raiz, entrada / SOURCE_ID)
    _para_o_layout_novo(
        entrada / SOURCE_ID,
        [entrada / SOURCE_ID / p.relative_to(raiz) for p in outubro],
        copiar=True,
    )
    lake = tmp_path / "lake"
    assert not converter.convert(entrada / SOURCE_ID, lake).errors

    report = lake_audit(
        lake, input_dir=entrada, converters={SOURCE_ID: converter}, rehash=True
    )

    assert report.ok, report.to_text()
    assert report.ignored.get("gemeo") == len(outubro)


def test_mes_gravado_com_o_nome_antigo_e_reescrito_uma_vez_com_o_novo(
    bruto: tuple[Path, list[Path]], tmp_path: Path
) -> None:
    raiz, antigos = bruto
    entrada = tmp_path / "entrada"
    shutil.copytree(raiz, entrada / SOURCE_ID)
    lake = tmp_path / "lake"
    assert not converter.convert(entrada / SOURCE_ID, lake).errors
    arquivo = lake / SOURCE_ID / "empresas/ano=2026/mes=10/empresas_202610.parquet"
    assert _membros(arquivo)["Empresas0"]["origin_file"] == "Empresas0@20261012.zip"
    # O mesmo ZIP aparece no layout novo (como a coleta passou a gravar).
    outubro = [
        entrada / SOURCE_ID / p.relative_to(raiz)
        for p in antigos
        if "/2026-10/" in p.as_posix()
    ]
    _para_o_layout_novo(entrada / SOURCE_ID, outubro, copiar=True)
    nao_outubro = arquivo.parent.parent / "mes=09"
    antes = {p: p.stat().st_mtime_ns for p in nao_outubro.rglob("*.parquet")}

    res = converter.convert(entrada / SOURCE_ID, lake)

    assert not res.errors
    membros = _membros(arquivo)
    assert membros["Empresas0"]["origin_file"] == "empresas_0_2026-10@20261012.zip"
    assert {p: p.stat().st_mtime_ns for p in nao_outubro.rglob("*.parquet")} == antes
    report = lake_audit(
        lake, input_dir=entrada, converters={SOURCE_ID: converter}, rehash=True
    )
    assert report.ok, report.to_text()
    # Segunda execução: nada a reescrever.
    depois = arquivo.stat().st_mtime_ns
    res2 = converter.convert(entrada / SOURCE_ID, lake)
    assert not res2.errors and res2.converted == 0
    assert arquivo.stat().st_mtime_ns == depois
