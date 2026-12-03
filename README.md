# Motor Federado de Busca Acadêmica (`academic-metasearch`)

> **Trilha de Atuação:** Trilha de Pesquisa | **Versão:** `1.3.0` | **Escopo:** 100% fontes abertas e gratuitas (zero chaves de API)

Ferramenta computacional modular em Python para metabusca simultânea em **18 fontes científicas ativas 100% gratuitas e sem exigência de chave de API** (14 indexadores REST de busca direta + 4 repositórios universitários e de pesquisa via OAI-PMH, além de 3 conectores legados opcionais via CLI), equipada com **Construtor Booleano Guiado no terminal**, revisão gramatical, tradução paralela opcional para o Inglês, adaptação automática por indexador e exportação estruturada em **Excel (`.xlsx`)**, **CSV** e **Log de Auditoria**.

---

## 1. Contexto, Problema e Propósito
Na pesquisa acadêmica (como em revisões bibliográficas, dissertações e levantamentos exploratórios na Unesp e em outras instituições), o pesquisador enfrenta quatro gargalos práticos ao levantar literatura científica:
1. **Fragmentação de plataformas:** artigos, teses e conjuntos de dados estão dispersos entre indexadores globais (OpenAlex, Crossref, DOAJ, PubMed, ERIC, arXiv) e portais nacionais/latino-americanos (BDTD, Oasisbr, LA Referencia, repositórios OAI-PMH).
2. **Incompatibilidade de sintaxe e limites:** operadores booleanos (`AND`, `OR`, `NOT`), aspas e tamanho máximo de consulta mudam de base para base — uma query válida no OpenAlex falha ou zera no DOAJ, PubMed ou arXiv.
3. **Barreira idiomática e erro manual:** buscas formuladas apenas em português perdem grande parte da produção indexada internacionalmente; já a tradução manual e a proteção de siglas técnicas induzem erros.
4. **Retrabalho e falta de rastreabilidade:** consolidar planilhas, remover duplicatas entre bases e justificar metodologicamente o que falhou ou retornou zero em cada portal consome tempo que deveria estar na análise científica.

O **`academic-metasearch`** unifica todo esse processo em um assistente interativo no terminal:
* Conduz a montagem booleana passo a passo (sem exigir conhecimento prévio de operadores, com geração combinatória e proteção contra perda de buscas);
* Realiza correção ortográfica/acentuação em Português (preservando siglas como `ETEC`, `BNDES`, `UFSM`) e sugere **Lista Paralela Traduzida para o Inglês** via APIs públicas gratuitas;
* Adapta e pré-visualiza a query enviada para cada indexador respeitando seus limites;
* Deduplica e entrega tudo organizado em uma pasta exclusiva (`pesquisas/<nome>/`) com planilha Excel formatada, CSV e relatório de auditoria com diagnósticos `E01–E08`.

---

## 2. Instalação e Execução

**Pré-requisito:** Python **3.11+** instalado no computador.

### Passo 1 — Clonar, criar ambiente virtual e instalar dependências (1ª vez)

**Windows (PowerShell ou CMD):**
~~~powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
~~~

**Linux, macOS ou WSL (Ubuntu):**
~~~bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
~~~

### Passo 2 — Iniciar o Motor de Busca
Com o ambiente `.venv` ativado na raiz do projeto, execute:
~~~bash
python main.py
~~~

O assistente interativo verifica automaticamente sua conexão com a internet e conduz pelas etapas:
1. **Seleção unificada de grupos, subgrupos ou bases individuais** (com filtragem numérica simples de todas as fontes ativas);
2. **Identificação da pesquisa** (cria `pesquisas/<nome>/` com tudo isolado e sempre iniciado do zero);
3. **Identificação acadêmica opcional** (e-mail institucional para *Polite Pool*);
4. **Definição das buscas** pelo **Construtor Guiado no Terminal** (ou pelo **Modo Avançado** editando `<nome>.txt`);
5. **Pré-visualização por indexador** (com opção de editar/excluir buscas geradas ou personalizar um indexador específico antes de disparar).

---

## 3. Fontes Integradas por Grupos e Subgrupos (Zero Chaves de API)

| Grupo | Subgrupos / Escopo | Fontes ativas incluídas |
| :--- | :--- | :--- |
| **`[1] geral`** *(9 bases)* | `1a` Globais Abertas / `1b` Brasil & LatAm | `openalex`, `crossref`, `doaj`, `openaire`, `zenodo`, `dataverse`, `la_referencia`, `bdtd`, `oasisbr` |
| **`[2] brasil`** *(2 subgrupos)* | `2a` Portais Nacionais/LatAm / `2b` Repositórios OAI-PMH | `bdtd`, `oasisbr`, `la_referencia` + `REPOSITORIO_UNESP`, `REPOSITORIO_IPEA`, `RBI_UNICAMP`, `DIALNET` |
| **`[3] saude`** *(4 bases)* | `3a` Saúde & Biomedicina / `3b` Apoio | `pubmed`, `europe_pmc`, `openalex`, `doaj` |
| **`[4] educacao`** *(5 bases)* | `4a` Educação / `4b` Apoio Aberto | `eric`, `openalex`, `doaj`, `bdtd`, `oasisbr` |
| **`[5] exatas`** *(3 bases)* | `5a` Preprints & Datasets / `5b` Apoio | `arxiv`, `datacite`, `openalex` |
| **`[6] todos`** *(18 fontes ativas)* | 14 bases diretas + 4 OAI-PMH verificados | Varredura completa unificada |

> **Conectores legados (opcionais via `--apis`):** `scielo`, `brcris` e `hal` seguem preservados no código (`src/metasearch/connectors/`), mas foram removidos dos blocos padrão após verificações em produção apontarem bloqueios anti-bot ou migração de API; sua cobertura continua atendida por `openalex`, `crossref`, `doaj`, `bdtd` e `oasisbr`.

---

## 4. Estrutura do Projeto

~~~text
academic-metasearch/
├── main.py                              # Ponto de entrada principal (assistente interativo e CLI)
├── DESCRITORES_MODELO.txt               # Modelo raiz de referência com tabela de limites dos indexadores
├── manifest.yaml                        # Manifesto de execução e metadados do projeto
├── requirements.txt                     # Dependências Python enxutas
├── AGENTS.md                            # Constituição do Harness (arquitetura, LGPD e testes)
├── .github/skills/                      # Skills base de engenharia (OAI, DomainProfile, pytest offline)
├── .agents/skills/                      # Skills de resiliência, auditoria E01–E08, QA/Spec e estratégia
├── docs/
│   ├── specs/project_spec.md            # Especificação técnica e casos de erro (E01–E08)
│   ├── GUIA_E_CASO_DE_USO.md            # Tradução acessível das dificuldades reais, caso de uso e limites
│   └── ROTEIRO_PITCH.md                 # Roteiro cronometrado do vídeo (4–8 min) e respostas ao projeto.txt
├── data/
│   ├── keywords.example.txt             # Exemplo enxuto de descritores
│   └── oai_endpoints.example.txt        # Lista configurável de repositórios universitários OAI-PMH
├── src/metasearch/
│   ├── config.py                        # Timeouts, delays e variáveis de execução
│   ├── loaders.py                       # Leitores .txt, validação de nomes e modelo de descritores
│   ├── translator.py                    # Correção ortográfica PT-BR (LanguageTool) e tradução PT->EN em cascata
│   ├── query_builder.py                 # Construtor Booleano Guiado com análise combinatória e esgotamento
│   ├── query_adapter.py                 # Adaptação de queries e limites individuais por indexador
│   ├── resilience.py                    # Verificação de rede, rate limit, Circuit Breaker, log e diagnósticos
│   ├── scoring.py                       # Pontuação lexical BM25 (normalização de acentos e filtro NOT)
│   ├── storage.py                       # Deduplicação em SQLite (WAL) e exportação CSV/Excel formatado
│   ├── pipeline.py                      # Orquestrador paralelo multi-thread com progresso por query
│   ├── interactive.py                   # Fluxo interativo guiado e pré-visualização por indexador
│   └── connectors/                      # Conectores REST isolados + módulo OAI-PMH paralelo
└── tests/                               # Suíte de testes unitários offline (pytest)
~~~

---

## 5. Saídas Geradas (`pesquisas/<nome>/`)
* **`resultados_busca.xlsx` e `resultados_busca.csv`** — tabela consolidada com **10 colunas**:
  1. `ID_Registro`: identificador único (`ANO-HASH`).
  2. `Fonte_API`: base que retornou o registro com melhor score.
  3. `Tokens_Capturados`: descritores localizados no título/resumo (`KW:termo`) ou `Match_Indexador` (quando a base encontrou o texto completo/tag sem retornar o termo no título/resumo).
  4. `Score_Confianca`: índice lexical BM25 (`0.0` a `1.0`).
  5. `Titulo` | 6. `Autores` | 7. `Veiculo_Repositorio` | 8. `Ano` | 9. `URL` | 10. `Query_Origem` (eixo da busca).
* **`auditoria_apis.log`** — relatório alinhado por consulta, resumo final e seção `3) DIAGNOSTICO E COMO AGIR` mapeada para os códigos `E01–E08` de `docs/specs/project_spec.md`.
* **`<nome>.txt`** — registro exato das expressões booleanas aprovadas na pesquisa.

---

## 6. Qualidade, Testes e Reprodutibilidade
Para validar integralmente o sistema sem depender de internet (via *mocks* HTTP e dados sintéticos):
~~~bash
pytest -v
~~~

---

## 7. Abordagem de IA (Ferramenta vs. Componente)

### (a) IA como Ferramenta no Desenvolvimento
O projeto foi desenvolvido de forma iterativa com engenharia assistida por IA, guiada por **Spec-Driven Development** (`docs/specs/project_spec.md`) e **Harness** (`AGENTS.md` + `.github/skills/` + `.agents/skills/`), em duas frentes principais:
1. **Construção, depuração e testes em campo (WSL2):** com apoio da IA e validação humana contínua, o projeto foi auditado para operar **100% sem chaves de API** (removendo exigências de `CORE` e `Semantic Scholar`), teve bugs reais corrigidos (como caractere `z` residual em `interactive.py`, persistência de `Query_Origem`, parsing XML de `efetch` no PubMed e tipos mistos no OpenAIRE), ganhou isolamento por pasta em `pesquisas/<nome>/` protegendo `DESCRITORES_MODELO.txt`, e passou por testes reais de conectividade que consolidaram o pool de **18 fontes ativas** (confirmando HTTP 200 em UNESP, IPEA, UNICAMP e DIALNET, ajustando `Oasisbr`/`BDTD` para IPv4 + 30s e aposentando dos blocos padrão `SciELO` [403 Cloudflare], `BrCris` [404] e `HAL` [conexão recusada em WSL2]). Nessa fase também foi criado o Construtor Booleano Guiado com proteção de siglas (`ETEC`) no LanguageTool, tradução paralela e pré-visualização por indexador (atingindo 57 testes aprovados).
2. **Alinhamento SDD, Harness e auditoria final:** em revisão técnica cruzada entre código, Spec, `projeto.txt` e rubrica, às 3 skills base originais em `.github/skills/` (`add-oai-connector`, `domain-profile-hook`, `synthetic-pytest`) somaram-se **4 Skills** de auditoria, resiliência e estratégia em `.agents/skills/`, alinhadas versões (`1.3.0`) e contagens de fontes (`18` ativas + `3` legadas), adicionados os **Casos de Erro `E01–E08`** dialogando com o `auditoria_apis.log`, corrigida a propagação de exclusões `NOT` comuns ao lote OAI-PMH e ampliada a suíte offline para **59 testes aprovados**.

### (b) IA como Componente da Solução (Runtime)
Em tempo de execução, **o software não utiliza LLMs generativos nem realizou treinamento de modelos de Machine Learning** (portanto, não há base de treino, particionamento treino/validação/teste ou ajuste de hiperparâmetros):
* **Montagem e adaptação de queries (`query_builder.py`, `query_adapter.py`):** regras determinísticas e combinatórias;
* **Pontuação e ranqueamento (`scoring.py`):** algoritmo lexical **BM25** clássico com normalização de acentos e enforcement local de `NOT`;
* **Deduplicação (`storage.py`):** normalização determinística de títulos em SQLite;
* **Apoio linguístico opcional (`translator.py`):** nas etapas opcionais de ortografia PT-BR e tradução PT→EN do Construtor Guiado, consulta APIs públicas gratuitas sem chave (**LanguageTool** e cascata **MyMemory / Google público / Lingva**) sempre sob validação e aprovação humana.

---

## 8. Aspectos Éticos, Segurança, Transparência e Validação
* **Privacidade e LGPD:** coleta restrita a metadados bibliográficos públicos, zero chaves/segredos no código e sanitização automática de URLs/tokens nos logs (`sanitizar_detalhe`).
* **Polite Scraping:** respeito a intervalos por API (`delays`), `User-Agent` identificável e *Circuit Breaker* automático.
* **Transparência e Limites da Automação:** o ranqueamento BM25 é um auxílio de triagem lexical e não substitui a leitura crítica do pesquisador; traduções automáticas e resultados dependem da cobertura momentânea de cada fonte externa (auditável via `auditoria_apis.log`).
* **Validação do Código Gerado por IA:** revisão técnica contínua, testes reais contra APIs (que motivaram o rebaixamento de `scielo`, `brcris`, `hal`, `redalyc` e `clacso`), auditoria de aderência entre código e Spec e suíte automatizada offline (`pytest -v`).

---

## 9. Potencialidades e Adaptações Futuras
1. **Ampliação de Repositórios Universitários e Bases Gratuitas:** inclusão em massa de repositórios de universidades federais, estaduais, particulares e *think tanks* via `OAI-PMH`, além de novas APIs abertas gratuitas (*DBLP*, *OSF Preprints*, *bioRxiv/medRxiv*, *PLOS*).
2. **Novo Modelo de `Score_Confianca` e Avaliação Pós-Entrega do *Output*:** aperfeiçoamento do ranqueamento (peso maior no Título e cobertura real de blocos `AND`) e auditoria automática de qualidade sobre a planilha gerada.
3. **Perfis Temáticos Externos (`DomainProfile`):** acoplamento via JSON para redes de autores (prosopografia), vocabulários controlados e filtros anti-ruído específicos.

> Consulte também `docs/GUIA_E_CASO_DE_USO.md` para uma explicação em linguagem acessível das dificuldades técnicas enfrentadas e um guia de caso de uso.
