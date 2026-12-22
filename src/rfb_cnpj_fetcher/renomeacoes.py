"""Regra de renomeação do bruto da Receita Federal CNPJ (``quantilica.renomeacoes``).

Move as pastas legadas ``rfb-cnpj/<AAAA-MM>/<dataset>/<Arquivo>@<carimbo>.zip``
para o layout atual ``rfb-cnpj/<dataset>/<slug>_<AAAA-MM>@<carimbo>.zip``,
seguindo a mesma regra de :mod:`rfb_cnpj_fetcher.storage`.

Exemplos:
    - ``rfb-cnpj/2023-05/empresas/Empresas0@20250520.zip`` ->
      ``rfb-cnpj/empresas/empresas_0_2023-05@20250520.zip``
    - ``rfb-cnpj/2023-05/cnaes/Cnaes@20250520.zip`` ->
      ``rfb-cnpj/cnaes/cnaes_2023-05@20250520.zip``

Caminhos já no layout novo, de outra fonte ou fora de pasta ``AAAA-MM/``
devolvem ``None`` (idempotente). Caminhos sob ``AAAA-MM/`` fora do padrão
levantam ``ValueError``.
"""

from __future__ import annotations

import re

SOURCE_ID = "rfb-cnpj"

DATASETS = frozenset(
    {
        "cnaes",
        "empresas",
        "estabelecimentos",
        "motivos",
        "municipios",
        "naturezas",
        "paises",
        "qualificacoes",
        "simples",
        "socios",
    }
)
PARTICIONADOS = frozenset({"empresas", "estabelecimentos", "socios"})

_COMPETENCIA = re.compile(r"^(?:19|20)\d{2}-(?:0[1-9]|1[0-2])$")
_ARQUIVO = re.compile(
    r"^(?P<base>[A-Za-z]+)(?P<parte>\d+)?(?:-(?P<var>[A-Za-z0-9]+))?"
    r"(?P<carimbo>@\d{8}(?:T\d{6})?)?\.(?P<ext>zip)$",
    re.IGNORECASE,
)


def renomear(caminho: str) -> str | None:
    """Caminho novo do arquivo do bruto RFB CNPJ, ou ``None`` se não muda.

    Args:
        caminho: ``original_path`` relativo à raiz do bruto, por exemplo
            ``rfb-cnpj/2023-05/empresas/Empresas0@20250520.zip``.

    Raises:
        ValueError: O arquivo está sob ``AAAA-MM/``, mas o dataset, nome ou
            profundidade fogem do padrão conhecido.
    """
    partes = caminho.split("/")
    if len(partes) < 3 or partes[0] != SOURCE_ID:
        return None
    competencia = partes[1]
    if not _COMPETENCIA.match(competencia):
        return None
    if len(partes) != 4:
        raise ValueError(
            f"Caminho fora do padrão em {competencia}/: {'/'.join(partes[1:])!r}"
        )
    dataset = partes[2].lower()
    if dataset not in DATASETS:
        raise ValueError(
            f"Dataset desconhecido em {competencia}/: {'/'.join(partes[1:])!r}"
        )
    achado = _ARQUIVO.match(partes[3])
    if achado is None:
        raise ValueError(
            f"Arquivo fora do padrão em {competencia}/{dataset}/: {partes[3]!r}"
        )
    base = achado["base"].lower()
    parte = achado["parte"]
    if base != dataset:
        raise ValueError(
            f"Prefixo {achado['base']!r} não corresponde ao dataset {dataset!r}: "
            f"{partes[3]!r}"
        )
    if (parte is not None) != (dataset in PARTICIONADOS):
        raise ValueError(f"Parte numérica inesperada para {dataset!r}: {partes[3]!r}")
    slug = f"{base}_{parte}" if parte is not None else base
    if achado["var"]:
        slug = f"{slug}-{achado['var'].lower()}"
    carimbo = achado["carimbo"] or ""
    ext = achado["ext"].lower()
    return f"{SOURCE_ID}/{dataset}/{slug}_{competencia}{carimbo}.{ext}"
