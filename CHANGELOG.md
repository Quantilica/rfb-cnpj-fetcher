# Changelog

Todas as mudanças notáveis deste projeto serão documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/),
e este projeto adere ao [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Alterado

- **O que era cópia local passa a vir do `quantilica-core` e do `quantilica-analytics` (kit do fetcher).** `cli.py` usa `load_host_app`/`standalone_main`; o `convert` do plugin vem de `lazy_lake_convert`; `contrato()` usa `load_packaged_contract` do `quantilica-analytics`; o `ConvertResult` local dá lugar ao de `quantilica.analytics.lake`. Os testes de molde (identidade, CLI autônoma, `convert` sem o extra e documentação) viram uma classe de `quantilica.core.testing`; o que é próprio da fonte continua nos testes daqui. Nada muda na saída dos comandos; a CLI autônoma deixa de alterar `sys.argv` (no Windows, com `quantilica-core` até a 0.44.0, ela também deixa de expandir `~`, variáveis de ambiente e curingas nos argumentos). Os pisos sobem para `quantilica-core>=0.40.0` e `quantilica-analytics>=0.25.0`.

## [0.11.1] - 2026-12-23

### Corrigido
- O cliente HTTP do catálogo deixa de ser criado na importação do módulo: nasce na primeira requisição e passa pela configuração comum (`QUANTILICA_HTTP_ATTEMPTS`, `QUANTILICA_HTTP_RETRY_DELAY`, `QUANTILICA_HTTP_TIMEOUT`, `QUANTILICA_SSL_VERIFY` e `QUANTILICA_CA_BUNDLE`), com navegação emulada. Sem `QUANTILICA_HTTP_TIMEOUT`, o prazo continua 60 s; sem o host instalado, cai num cliente do core com a mesma verificação TLS.

## [0.11.0] - 2026-12-22

### Alterado
- **BREAKING (lake):** o conversor passa a gravar Parquet tipado (`schema_version = 2`, `contract_version = 2`) guiado pelos contratos empacotados em `src/rfb_cnpj_fetcher/contratos/*.columns.toml`. Datas `AAAAMMDD` viram `date32[day]` (sentinelas `"0"` e `"00000000"` viram nulo), `valor_capital_social` vira `decimal128(20, 2)` (unidade `R$`, separador decimal `,`), `opcao_simples` e `opcao_mei` viram `bool` (`S`/`N`), e códigos permanecem `string` com zeros à esquerda preservados. Colunas renomeadas em `empresas`, `estabelecimentos` e `socios` seguem os contratos (ex.: `capital_social` → `valor_capital_social`, `situacao_cadastral` → `codigo_situacao_cadastral`, `uf` → `sigla_uf`, `municipio` → `codigo_municipio_rfb`, `faixa_etaria` → `codigo_faixa_etaria`).

### Adicionado
- Contratos de colunas TOML para os 10 datasets em `src/rfb_cnpj_fetcher/contratos/*.columns.toml` e testes em `tests/test_lake_tipado.py`.
- Módulo `rfb_cnpj_fetcher.renomeacoes` registrado no entry point `quantilica.renomeacoes`, mapeando os caminhos do layout antigo do bruto (`<AAAA-MM>/<dataset>/<Arquivo>@<carimbo>.zip`) para o layout atual (`<dataset>/<slug>_<AAAA-MM>@<carimbo>.zip`), com testes em `tests/test_renomeacoes.py`.

## [0.10.0] - 2026-12-15

### Corrigido
- Pisos das dependências do extra `analysis`: `polars>=1.34.0` (com versões anteriores a leitura não recusa capital social inválido) e `duckdb>=1.4.2` (primeira com roda para o Python 3.14). A suíte passa na resolução mínima nos Pythons 3.12 e 3.14.

### Adicionado
- `LakeConverter.inventory(input_dir)`: para cada ZIP do bruto, o dataset que ele alimenta (`quantilica.core.lake.Planned`). Segue a mesma escolha do `convert`: por dataset, mês e parte, o vencedor espera um Parquet e as outras cópias saem do cálculo de cobertura, como `gemeo` (o mesmo ZIP sob o outro layout do bruto, ou uma cópia) ou `superado` (carimbo `@AAAAMMDD` mais antigo). Um ZIP cuja competência não se infere entra sem motivo (lacuna de cobertura); arquivo que não é de nenhum dataset não entra. Sem isso a auditoria do lake tratava os 37 ZIPs de uma competência presente nos dois layouts como arquivos sem Parquet.

### Alterado
- No empate de carimbo entre os dois layouts do bruto (`<AAAA-MM>/<dataset>/Empresas0@...zip` e `<dataset>/empresas_0_<AAAA-MM>@...zip`), vence o layout novo (o segundo, o que a coleta grava hoje); antes vencia o antigo. A chave do membro (`_origem`) continua sendo o nome do ZIP (`Empresas0`).
- Mês publicado cujo rodapé cita o ZIP pelo nome do outro layout (mesmo sha256, outro nome) é reescrito uma vez com o nome do layout vencedor, porque a auditoria procura o bruto por nome e digest. Só esse mês é lido de novo; as demais competências seguem sem reescrita.

## [0.9.1] - 2026-12-01

### Alterado

- O mínimo do `quantilica-analytics` (extra `analysis`) passa a 0.16.0. A conversão **não** usa `LakeWriter.session()`: por competência são poucos grupos (um por dataset), e os que pesam (`empresas`, `estabelecimentos`, `socios`, `simples`) levam minutos cada, então os 10 a 35 ms de abrir uma conexão DuckDB por grupo não aparecem no tempo total. Manter a conexão aberta entre grupos também reteria o buffer pool do DuckDB enquanto o ZIP seguinte é extraído. Sem mudança de comportamento.

## [0.9.0] - 2026-11-28

### Adicionado
- `catalog`: `EXPECTED_FILES` (os arquivos canônicos esperados por grupo), `EXPECTED_FILE_COUNT` (37, conferido por teste contra os padrões de nome), `MAX_COMPETENCIAS_OLHADAS` (3) e `missing_files(entradas)`.

### Alterado
- CI e infraestrutura alinhados ao template (fetcher-template v0.2.1).

### Corrigido
- `catalog`: a competência mais recente passa a ser conferida contra os 37 arquivos esperados. Antes só `comps[0]` era olhada: uma pasta nova ainda vazia (ou com nomes que nenhum padrão reconhece) dava 0 arquivos com saída 0, e uma publicação parcial dava poucos arquivos sem nenhum aviso. Agora: competência incompleta baixa o que há e avisa em WARNING o que falta (contagem e nomes); competência vazia avisa e recua para a anterior completa, até `MAX_COMPETENCIAS_OLHADAS` competências (registrando qual usou; sem nenhuma completa, usa a primeira com arquivos); nenhuma com arquivo é `RuntimeError`, não lista vazia.
- `storage`: a docstring do módulo descrevia um layout antigo (`<raiz>/<competência>/<grupo>/<Nome>@AAAAMMDD.zip`); o real é `<raiz>/<grupo>/<slug>_<competência>@AAAAMMDD.zip`. O README também.

## [0.8.0] - 2026-11-16
### Alterado
- **Quebra de layout no lake: um Parquet por dataset e mês.** Os ZIPs do mesmo dataset e mês (`Empresas0` a `Empresas9`, `Estabelecimentos0` a `9`, `Socios0` a `9`, e também os arquivos únicos como `Simples` e `Cnaes`) viram um Parquet só, escrito por `LakeWriter.write_group`. Antes e depois, em `rfb-cnpj/<dataset>/ano=AAAA/mes=MM/`:
  - antes: `Empresas0.parquet` ... `Empresas9.parquet` (10 arquivos por mês em `empresas`, `estabelecimentos` e `socios`; 1 nos demais);
  - depois: `empresas_AAAAMM.parquet`, `estabelecimentos_AAAAMM.parquet`, `socios_AAAAMM.parquet`, `simples_AAAAMM.parquet`, `cnaes_AAAAMM.parquet`... (1 por dataset e mês, sem sufixo `-NNN`, qualquer que seja o tamanho).
  - As pastas `ano=`/`mes=` não mudam. Cada linha ganha a coluna `_origem` (o arquivo do ZIP de onde veio, ex.: `Empresas3`) e o rodapé do Parquet lista os ZIPs (`quantilica.members`, com sha256 e linhas de cada um). A parte do ZIP não vira coluna de dados: ela divide as empresas por faixa de CNPJ, sem significado de negócio.
  - Na reconversão os Parquets antigos do mês saem sozinhos depois que o novo é publicado, desde que o sha256 de origem de cada um seja de um ZIP do grupo; um Parquet antigo cujo ZIP já não está no bruto fica no lake (o grupo não tem as linhas dele) e deve ser apagado à mão.
- A leitura do CSV seleciona só as colunas do layout: linha com campos a mais não cria `column7`... no Parquet (como já era). `.csv`/`.txt` soltos também passam pela transcodificação de bytes C1. A pasta de extração usa o prefixo de trabalho e o `owner.json` do analytics.
- O mês é escrito numa passada só e em streaming (o DuckDB lê o CSV extraído e o Parquet do mês sai por `COPY`); só um ZIP fica extraído no disco por vez. `estabelecimentos` chega a cerca de 3 GB de Parquet por mês, acima da faixa de 64 MB a 1 GB do lake, porque o grupo é sempre um arquivo só.
- Um ZIP novo ou alterado reescreve o Parquet do mês inteiro, mas só o ZIP novo é extraído e lido; os outros têm as linhas copiadas do arquivo existente.
- **Mês incompleto não é reescrito.** Se o arquivo publicado do mês tem um ZIP (`quantilica.members`) que não está mais no bruto, o mês fica como está e `errors` traz `<grupo>: mês incompleto: faltam <chaves>`; nada é descartado em silêncio. Para tirar um ZIP de propósito, apague o Parquet do mês e reconverta.
- Parquet antigo (um por ZIP) que permanece no mês porque o sha256 de origem não é de nenhum ZIP do grupo (ex.: outra safra do mesmo ZIP) vai para `errors`, com o caminho: as linhas dele ficam duplicadas até você apagá-lo.
- Um ZIP corrompido ou ilegível (`BadZipFile`, `zlib.error`, `EOFError`, `OSError`, `StorageError`) é erro do mês: nada daquele mês é publicado e os demais meses e datasets seguem.
- O mesmo ZIP nos dois layouts do bruto (`empresas/empresas_0_2026-10@...zip` e `2026-10/empresas/Empresas0@...zip`) entra uma vez, pela parte: vale o carimbo `@AAAAMMDD` mais recente e, no empate, o layout atual. A chave do membro (`_origem`) é o nome do layout atual (`Empresas0`). Arquivo de correção (`Estabelecimentos6-RF...zip`) é outro membro e não substitui o original. Partes com carimbos diferentes no mesmo mês geram um aviso no log.
- O sha256 do ZIP vem do manifest lateral quando ele registra tamanho igual ao do arquivo e o arquivo não foi modificado depois do manifest; senão é recalculado. `RFB_CNPJ_FETCHER_REHASH=1` desliga o atalho.
- O reconversor passa a registrar `contract_version` (1) e `converter_version` ("1") em cada membro; mudar o layout ou a leitura do CSV e subir uma delas reconverte o mês.
- `ConvertResult.converted` e `skipped` continuam contando ZIPs; cada mensagem de `errors` agora começa pelo grupo (`socios_202610: ...`) e um ZIP com erro impede a escrita do mês daquele dataset.
- Exige `quantilica-analytics>=0.12.0` no extra `analysis` (`write_group`).
- Documentação dos dados: a seção "No lake" dos dez datasets descreve o arquivo mensal e `_origem`.

### Adicionado
- Testes: identidade do registro conferida.
- Testes de equivalência do agrupamento: o conteúdo do lake (linhas, colunas e tipos, linhas ordenadas por dataset e mês) é igual ao do conversor de um Parquet por ZIP (`tests/golden/lake_antes_do_agrupamento.json`, gerado antes da mudança com o código do commit anterior, que também cobre linhas sem aspas, curtas e longas); a migração é testada com o conversor antigo real, extraído do commit pelo git, mais segunda execução sem reescrita, migração do layout antigo sem linhas duplicadas e `lake_audit` limpo.

### Corrigido
- CI: o pyproject declara o PyPI antes do índice Quantilica (`[[tool.uv.index]]`), e o workflow perde `--index` e `--index-strategy`. Com a estratégia padrão `first-index`, o `uv sync` só consulta o índice para o que não está no PyPI (`quantilica-analytics`) e deixa de receber o 503 intermitente que o GitHub Pages devolve a caminhos inexistentes.
- `catalog`: comentário no tratamento de falha de rede da descoberta do token de share, deixando explícito que o aviso do fallback (logo abaixo) já registra o erro. Sem mudança de comportamento.

## [0.7.0] - 2026-11-14

### Alterado
- Domínio temático do registro passa de `empresas` para `fiscal`, igual à área da fonte no hub do portal.
- Requer `quantilica-core>=0.19.0` (e `quantilica-cli>=0.17.0` como host).
- `FetcherInfo.licenca` passa a declarar a licença da fonte: Sem licença declarada; dados públicos pela Lei 12.527/2011 (LAI) e Decreto 8.777/2016.

### Adicionado
- O fetcher declara os fatos da fonte (`FetcherInfo`: id canônico, apelidos, órgão, licença, página e cadência) para o registro de fetchers da Quantilica.

## [0.6.0] - 2026-11-10

### Alterado
- Exige `quantilica-analytics>=0.11.2` no extra `analysis`: as versões 0.10.0 a 0.11.1 recusavam os ZIPs reais da Receita, cujo arquivo de dados não termina em `.csv` nem `.txt`.

### Adicionado
- Documentação dos dados em `docs/`, conforme a norma de documentação dos dados: página da fonte, página de cada um dos dez datasets com dicionário de todas as variáveis e esquema de referência do lake. Um teste a verifica.

## [0.5.3] - 2026-11-04

### Corrigido
- Sem o extra `analysis`, o comando `convert` termina com código 1 e a instrução de instalação (`quantilica install rfb-cnpj --extra analysis`), sem traceback.

### Alterado
- O diretório de saída padrão (`/data/rfb-cnpj`) passa a ser declarado explicitamente no plugin; o valor não muda.

## [0.5.2] - 2026-11-04

### Corrigido
- Política de frescor volta a F1 (`HEAD_OR_MANIFEST`): `REMOTE_ONLY` (F3, para fontes sem validadores) causava re-download diário de fontes com Last-Modified/ETag, porque descartava o Last-Modified e o nome do arquivo caía em `@hoje`.

### Alterado
- Exige `quantilica-core>=0.16.0`.

## [0.5.1] - 2026-10-29

### Corrigido
- `convert` fixa aspas duplas como `quote` e `escape` na leitura dos ZIPs. Antes, o
  DuckDB podia detectar o apóstrofo de uma razão social (`D'AGUA`) como escape e
  abortar o arquivo com `CSV Error on Line`; numa competência inteira, metade dos
  arquivos de empresas, estabelecimentos e sócios falhava.
- `convert` lê os ZIPs com uma só thread do DuckDB: há complementos de endereço com
  quebra de linha entre aspas, que o leitor paralelo recusa.
- Arquivos com bytes entre 0x80 e 0x9F (válidos em Latin-1) deixam de falhar com
  "File is not latin-1 encoded".
- Extra `analysis` exige `quantilica-analytics>=0.6.0`.

## [0.5.0] - 2026-10-27

### Adicionado
- Módulo `rfb_cnpj_fetcher.lake` e entry point `quantilica.lake`: conversão dos arquivos ZIP da Receita Federal para o formato universal Parquet com particionamento Hive (`ano=/mes=`).
- Comandos CLI `convert` e `pipeline` integrados via SDK do `FetcherApp`, com suporte a `--lake`, `--dataset` e `--force`.
- Extra `analysis` agora inclui `duckdb>=1.2.0` e `quantilica-analytics>=0.5.0` para conversão em streaming com metadados de proveniência e descritor `_dataset.json`.
- Dependência de base `quantilica-core` atualizada para `>=0.13.0` para conformidade com o contrato de layout Hive.

## [0.4.0] - 2026-10-20

### Adicionado
- `rfb_cnpj_fetcher.reader` (extra `analysis`): `read_file()` lê um ZIP baixado num
  DataFrame Polars tipado, com o layout dos dez grupos da Receita (Latin-1, `;`,
  campos entre aspas). Códigos (partes do CNPJ, CNAE, natureza, município, país)
  ficam como texto, com zeros à esquerda; `capital_social` é `Decimal(20, 2)`; datas
  `AAAAMMDD` viram `Date`, e só as sentinelas de "sem data" (`0`, `00000000`, vazio)
  viram nulo. Conversões estritas: linha com número de campos diferente do layout,
  data inválida ou capital não numérico levantam `ValueError` em vez de deslocar
  colunas ou virar nulo.
- `write_parquet()` delega ao `quantilica.analytics.writer.to_parquet`, com a
  proveniência do manifesto quando o ZIP de origem tem `.manifest.json`.

### Corrigido
- README: o grupo `municipios` traz o código de município da Receita (4 dígitos),
  não o do IBGE.

## [0.3.2] - 2026-10-20

### Corrigido
- Fallback do token de share e PROPFIND WebDAV resiliente a respostas XML vazias.
- Download sem header `Authorization` em URLs públicas via `dav/files/{token}`.
- Pin de `pytest-cov>=7.1` no grupo dev.

### Removido
- Removida dependência não utilizada `beautifulsoup4`.

### Alterado
- `cli.py` protege o import do plugin; sem o host a CLI standalone sai com código 1 e orienta `quantilica install rfb-cnpj`.

## [0.3.1] - 2026-08-30
### Alterado
- Docstrings de exceção atualizadas para os tipos `httpx2` (`httpx2.HTTPError`), alinhadas à migração do `quantilica-core`.
- Dependência `quantilica-core` elevada para `>=0.6.0`.

## [0.3.0] - 2026-08-07
### Alterado
- Refatoração arquitetural: Remoção de dependências (`quantilica-cli` e `quantilica-catalog`) e limpeza de imports. Os fetchers agora são pacotes de extração puros, dependendo estritamente do `quantilica-core`.

## [0.2.0] - 2026-08-02

### Alterado

- Atualizada a origem de dados para o repositório Nextcloud da Receita Federal
  em `https://arquivos.receitafederal.gov.br/`.
- Implementada navegação e listagem via protocolo WebDAV (`/public.php/webdav/Dados/Cadastros/CNPJ/`)
  com resolução dinâmica do token de compartilhamento público e cabeçalhos de autenticação Basic.

## [0.1.0] - 2026-08-02


Versão inicial do pacote.

### Adicionado

- Descoberta dinâmica de competências e arquivos via scraping do índice HTTP
  do portal `dadosabertos.rfb.gov.br/CNPJ/dados_abertos_cnpj/`.
- CLI standalone (`rfb-cnpj-fetcher`) com subcomandos `sync` e `list`
  (argparse, sem dependência de Typer/Rich).
- Plugin Typer para integração com `quantilica-cli` (`quantilica rfb-cnpj`).
- Suporte a 10 grupos de dados brutos: `empresas`, `estabelecimentos`,
  `socios`, `simples`, `cnaes`, `naturezas`, `qualificacoes`, `municipios`,
  `paises` e `motivos`.
- Opção `--competencia YYYY-MM` para selecionar competência específica.
- Opção `--all` para sincronizar o histórico completo de competências.
- Seleção de grupos por argumentos posicionais (`sync empresas socios`).
- Manifesto SHA-256 por arquivo via `quantilica-core`.
- Barras de progresso duplas (batch + bytes) via Rich + `quantilica.core.cli`.
- Storage seguindo convenção de nomenclatura `<base>@<YYYYMMDD>.zip` do ecossistema.
