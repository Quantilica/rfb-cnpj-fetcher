# rfb-cnpj-fetcher

O `rfb-cnpj-fetcher` é um pacote responsável por baixar e organizar os dados públicos de CNPJ da Receita Federal do Brasil. Ele coleta os arquivos brutos (ZIP) do repositório oficial da Receita Federal [`arquivos.receitafederal.gov.br`](https://arquivos.receitafederal.gov.br/), organizados por competência mensal, permitindo o acompanhamento de todo o cadastro (empresas, estabelecimentos, sócios, etc.).

Para acessar a documentação completa do ecossistema, incluindo este pacote, visite: [https://docs.quantilica.com](https://docs.quantilica.com)


## Instalação

```bash
# Via CLI unificada (recomendado)
quantilica install rfb-cnpj
quantilica install rfb-cnpj --extra analysis

# Ou como biblioteca no seu projeto
uv add rfb-cnpj-fetcher --index https://index.quantilica.com/simple/
uv add 'rfb-cnpj-fetcher[analysis]' --index https://index.quantilica.com/simple/
```

**Requisitos:** Python 3.12+

## Uso

### CLI standalone

```bash
# Listar arquivos da competência vigente por grupo
rfb-cnpj-fetcher list

# Baixar competência mais recente (todos os grupos)
rfb-cnpj-fetcher sync

# Baixar grupos específicos da competência mais recente
rfb-cnpj-fetcher sync empresas socios simples

# Verificar o plano de download ou simular sem baixar
rfb-cnpj-fetcher check
rfb-cnpj-fetcher sync --dry-run

# Saída customizada
rfb-cnpj-fetcher sync -o ./dados/rfb-cnpj
```

### Via quantilica-cli

```bash
quantilica rfb-cnpj list
quantilica rfb-cnpj check
quantilica rfb-cnpj sync
quantilica rfb-cnpj sync empresas socios --workers 8
quantilica rfb-cnpj sync --dry-run simples cnaes
```

### Leitura (extra `analysis`)

```bash
uv add 'rfb-cnpj-fetcher[analysis]' --index https://index.quantilica.com/simple/
```

```python
from pathlib import Path

from rfb_cnpj_fetcher.reader import read_file, write_parquet

path = Path("/data/rfb-cnpj/empresas/empresas_0_2026-10@20261012.zip")
df = read_file(path)  # grupo inferido da pasta; ou read_file(path, "empresas")
write_parquet(df, Path("empresas0.parquet"), source_path=path)
```

Códigos ficam como texto (com zeros à esquerda), `capital_social` como
`Decimal(20, 2)` e datas como `Date`. Só as sentinelas de "sem data" da Receita
(`0`, `00000000`, vazio) viram nulo; linha com número de campos diferente do
layout, data inválida ou capital não numérico levantam `ValueError`.

## Grupos disponíveis

| Grupo | Conteúdo |
|---|---|
| `empresas` | CNPJ básico, razão social, natureza jurídica, porte |
| `estabelecimentos` | CNPJ completo, endereço, telefone, situação cadastral |
| `socios` | Quadro societário, qualificação, faixa etária |
| `simples` | Opção Simples Nacional e MEI |
| `cnaes` | Tabela de CNAEs |
| `naturezas` | Tabela de naturezas jurídicas |
| `qualificacoes` | Tabela de qualificações de sócios |
| `municipios` | Tabela de municípios da Receita (código de 4 dígitos, não o do IBGE) |
| `paises` | Tabela de países |
| `motivos` | Tabela de motivos de situação cadastral |

## Competência mais recente e completude

A descoberta olha a competência (`AAAA-MM`) mais recente da fonte e a confere contra os
37 arquivos que cada competência traz (`Empresas0` a `Empresas9`, `Estabelecimentos0` a
`9`, `Socios0` a `9`, e `Simples`, `Cnaes`, `Naturezas`, `Qualificacoes`, `Municipios`,
`Paises` e `Motivos`):

- **Completa**: segue normalmente.
- **Incompleta** (publicação em andamento, ou um arquivo com nome novo que nenhum padrão
  reconhece): baixa o que há e avisa em WARNING quais dos 37 faltam.
- **Vazia** (pasta nova ainda sem arquivos): avisa em WARNING e recua para a competência
  anterior completa (até três competências), em vez de entregar 0 arquivos com saída 0. Se
  nenhuma delas tem arquivo, o comando falha com erro.

## Estrutura de saída

```
/data/rfb-cnpj/
├── empresas/
│   ├── empresas_0_2025-07@20250710.zip
│   └── empresas_0_2025-07@20250710.zip.manifest.json
├── estabelecimentos/
│   └── estabelecimentos_0_2025-07@20250710.zip
├── socios/
│   └── socios_0_2025-07@20250710.zip
└── simples/
    └── simples_2025-07@20250710.zip
```

A competência vai no nome do arquivo, não numa pasta. Cada arquivo `.zip` é acompanhado de um manifesto JSON com checksum SHA-256,
URL de origem, produtor e timestamp de download.

## Contratos de colunas e lake tipado

O conversor para o lake (`quantilica rfb-cnpj convert`, extra `analysis`) aplica os contratos de colunas empacotados em `src/rfb_cnpj_fetcher/contratos/*.columns.toml` (`schema_version = 2`, `contract_version = 2`). Valores monetários (`valor_capital_social` em `empresas`) são gravados como `decimal128(20, 2)`, datas (`AAAAMMDD`, sentinelas `"0"` e `"00000000"` viram nulo) como `date32[day]`, indicadores fechados (`opcao_simples`, `opcao_mei`) como `bool` e códigos/identificadores como `string` com zeros à esquerda preservados. O pacote também registra o entry point `quantilica.renomeacoes` para mapear o layout antigo do bruto (`<AAAA-MM>/<dataset>/<Arquivo>@<carimbo>.zip`) para o atual (`<dataset>/<slug>_<AAAA-MM>@<carimbo>.zip`).

## Documentação dos dados

O que cada dataset contém, de onde vem, como chega ao lake e os cuidados de uso: [docs/README.md](docs/README.md).

## Changelog

Ver [CHANGELOG.md](CHANGELOG.md).

## Licença

MIT — ver [LICENSE](LICENSE).
