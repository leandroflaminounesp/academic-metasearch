# 🔎 Motor Federado de Busca Acadêmica (`academic-metasearch`)

> **Trilha de Pesquisa** · **Versão `1.5.0`** · **100% Fontes Abertas e Gratuitas (Zero Chaves de API)** · **LGPD & Testes Offline**

Ferramenta computacional modular em Python para metabusca simultânea em **18 fontes científicas ativas e gratuitas** (14 indexadores REST de busca direta + 4 repositórios universitários e de pesquisa via OAI-PMH, além de 3 conectores legados opcionais via CLI). Equipada com **Construtor Booleano Guiado no terminal**, revisão gramatical, adaptação automática por indexador e exportação estruturada em **Excel (`.xlsx`)**, **CSV**, **SQLite** e **Log de Auditoria**.

---

## 🧭 1. Contexto, Problema e Propósito

Na pesquisa acadêmica — como em revisões bibliográficas, dissertações e levantamentos exploratórios na Unesp e em outras instituições — levantar literatura científica envolve quatro gargalos práticos:

1. **Fragmentação de plataformas:** artigos, teses e datasets estão espalhados entre indexadores globais (`OpenAlex`, `Crossref`, `DOAJ`, `PubMed`, `ERIC`, `arXiv`) e portais nacionais/latino-americanos (`BDTD`, `Oasisbr`, `LA Referencia`, repositórios OAI-PMH).
2. **Incompatibilidade de sintaxe e limites:** operadores booleanos (`AND`, `OR`, `NOT`), aspas e tamanho máximo de consulta variam entre plataformas — uma query válida no OpenAlex falha ou zera no DOAJ, PubMed ou arXiv.
3. **Barreira idiomática e risco de erro manual:** buscas apenas em português perdem grande parte da produção internacional, enquanto traduções manuais consomem tempo e podem corromper siglas técnicas.
4. **Retrabalho e baixa rastreabilidade:** unificar planilhas, remover duplicatas e documentar falhas ou retornos zerados por base exige esforço operacional repetitivo.

> [!TIP]
> **Como o `academic-metasearch` resolve:**
> - Conduz a montagem booleana passo a passo no terminal (com controle de aspas, exclusões `NOT` e combinações automáticas);
> - Corrige ortografia/acentuação em Português preservando siglas (`ETEC`, `BNDES`, `UFSM`);
> - Adapta e pré-visualiza a expressão para cada indexador respeitando seus limites antes de disparar;
> - Deduplica e entrega tudo isolado em `pesquisas/<nome>/` com planilha formatada, CSV e auditoria com diagnósticos `E01–E08`.

---

## ⚙️ 2. Instalação e Execução

**Pré-requisito:** Python **3.11+** instalado no computador.

### Passo 1 — Criar ambiente virtual e instalar dependências

**Windows (PowerShell ou CMD):**
~~~powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e .
~~~

**Linux, macOS ou WSL (Ubuntu):**
~~~bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
~~~

> [!NOTE]
> `pip install -e .` instala o projeto a partir do `pyproject.toml` em modo editável (os modelos e dados ficam na raiz do repositório) e cria o comando `academic-metasearch`. Para desenvolver e rodar as checagens de qualidade, use `pip install -e ".[dev]"`. A forma antiga (`pip install -r requirements.txt` + `python main.py`) continua funcionando.

### Passo 2 — Iniciar o Assistente Interativo

Com o ambiente `.venv` ativado na raiz do projeto, execute:
~~~bash
academic-metasearch
~~~

(equivalente a `python main.py`)

O assistente verifica automaticamente a conexão (`ONLINE`/`OFFLINE`) e conduz por 5 passos com confirmações obrigatórias (`[Sim (s) / Não (n)]` na linha abaixo), blocos visuais separados (preservando cores ANSI mesmo em linhas longas) e **navegação regressiva inteligente** (retorno imediato `v` ou saltos `v0..v4` com limpeza seletiva de checkpoints):

1. **Seleção unificada de fontes (`1.1`, `1.2a`, `1.2b`):** grupos, subgrupos, bases individuais ou filtro numérico misto em evidência;
2. **Identificação da pesquisa (`2`):** cria `pesquisas/<nome>/` sempre isolado, ciente do caminho percorrido (retorna para `1.2b` se o filtro numérico foi usado);
3. **Identificação acadêmica opcional (`3`):** e-mail institucional para prioridade cortês (*Polite Pool*) ou seguimento `EM BRANCO` com aviso colorido e confirmação explícita;
4. **Definição das buscas (`4.1`):** **Construtor Booleano Guiado** (Enter fluido com confirmação nos Passos 3/4/5/7, cálculo explícito de variantes, revisão PT-BR sem falsas maiúsculas e proteção de siglas) ou **Modo Avançado** editando `<nome>.txt`;
5. **Pré-visualização por indexador (`4.2`):** exibe 100% das consultas e adaptações com motivos diretos ao pesquisador antes das ações finais `[1..3]`, aceitando Enter para iniciar (com resumo e confirmação final antes do disparo, e barra de progresso em 2 linhas).

> [!TIP]
> **Higiene para GitHub:** o arquivo `.gitignore` já protege `.venv/`, `pesquisas/`, `output/`, `.env`, bancos SQLite e logs locais para manter o repositório limpo ao enviar código.
> [!NOTE]
> Também há suporte completo via linha de comando (`academic-metasearch --keywords ... --bloco geral --output-dir minha_busca`, ou `python main.py ...`). Execute `academic-metasearch --help` para ver todas as opções.

---

## 📚 3. Fontes Integradas por Grupos e Subgrupos (Zero Chaves de API)

| Grupo | Subgrupos / Escopo | Fontes ativas incluídas |
| :--- | :--- | :--- |
| `[1] geral` *(9 bases)* | `1a` Globais Abertas / `1b` Brasil & LatAm | `openalex`, `crossref`, `doaj`, `openaire`, `zenodo`, `dataverse`, `la_referencia`, `bdtd`, `oasisbr` |
| `[2] brasil` *(2 subgrupos)* | `2a` Portais Nacionais / `2b` OAI-PMH | `bdtd`, `oasisbr`, `la_referencia` + `REPOSITORIO_UNESP`, `REPOSITORIO_IPEA`, `RBI_UNICAMP`, `DIALNET` |
| `[3] saude` *(4 bases)* | `3a` Saúde & Biomedicina / `3b` Apoio | `pubmed`, `europe_pmc`, `openalex`, `doaj` |
| `[4] educacao` *(5 bases)* | `4a` Educação / `4b` Apoio Aberto | `eric`, `openalex`, `doaj`, `bdtd`, `oasisbr` |
| `[5] exatas` *(3 bases)* | `5a` Preprints & Datasets / `5b` Apoio | `arxiv`, `datacite`, `openalex` |
| `[6] todos` *(18 fontes ativas)* | 14 bases diretas + 4 OAI-PMH verificados | Varredura completa unificada |

> [!IMPORTANT]
> **Conectores legados (opcionais via `--apis`):** `scielo`, `brcris` e `hal` permanecem preservados em `src/metasearch/connectors/`, mas foram retirados dos blocos padrão após verificações em produção apontarem bloqueios anti-bot (`403`) ou mudança de API (`404`). Sua cobertura bibliográfica continua atendida por `openalex`, `crossref`, `doaj`, `bdtd` e `oasisbr`.

---

## 🗂️ 4. Arquitetura e Organização do Projeto

~~~text
academic-metasearch/
├── main.py                              # Atalho de execução sem instalar (chama metasearch.cli)
├── pyproject.toml                       # Empacotamento, comando `academic-metasearch`, pytest, ruff e mypy
├── DESCRITORES_MODELO.txt               # Modelo raiz protegido com referência de limites
├── .gitignore                           # Protege .venv/, pesquisas/, output/, .env e caches no Git
├── .env.example                         # Modelo de configuração local opcional (e-mail, paralelismo, TLS)
├── manifest.yaml                        # Manifesto de execução e metadados (v1.5.0)
├── requirements.txt                     # Dependências enxutas (espelha o pyproject.toml)
├── .github/workflows/ci.yml             # Integração contínua: pytest (Linux/Windows), ruff e mypy
├── AGENTS.md                            # Constituição do Harness (arquitetura, LGPD e testes)
├── .github/skills/                      # Skills base de engenharia (OAI, DomainProfile, pytest offline)
├── .agents/skills/                      # Skills operacionais (conectores, E01–E08, QA/Spec, modos de busca)
├── docs/
│   ├── specs/project_spec.md            # Especificação técnica e casos de erro (E01–E08)
│   ├── GUIA_E_CASO_DE_USO.md            # Desafios reais em linguagem simples e caso de uso auditado
│   ├── ROADMAP_EXPANSAO_GLOBAL.md       # Evoluções futuras planejadas
│   └── ROTEIRO_PITCH.md                 # Roteiro do vídeo de apresentação (cerca de 4 min)
├── data/
│   ├── keywords.example.txt             # Exemplo enxuto de descritores
│   └── oai_endpoints.example.txt        # Lista configurável de repositórios OAI-PMH
├── src/metasearch/
│   ├── cli.py                           # Linha de comando e entrada do assistente interativo
│   ├── config.py                        # Timeouts, delays e variáveis de ambiente
│   ├── loaders.py                       # Leitura .txt (UTF-8/cp1252), validação e modelo
│   ├── translator.py                    # Revisão ortográfica PT-BR (LanguageTool); tradução PT->EN reservada
│   ├── query_builder.py                 # Construtor Booleano Guiado com combinatória e esgotamento
│   ├── query_adapter.py                 # Adaptação de queries e limites por indexador
│   ├── resilience.py                    # Rede, rate limit, Circuit Breaker, log e diagnósticos E01–E08
│   ├── scoring.py                       # Pontuação lexical BM25 (sem acentos) e filtro NOT
│   ├── storage.py                       # Deduplicação em SQLite (WAL) e exportação CSV/XLSX
│   ├── pipeline.py                      # Orquestrador multi-thread com barra de progresso
│   ├── interactive.py                   # Fluxo interativo guiado e pré-visualização
│   └── connectors/                      # Conectores REST + OAI-PMH; base.py concentra o contrato comum
└── tests/                               # Suíte de 228 testes unitários offline (pytest)
~~~

---

## 📊 5. Saídas Geradas (`pesquisas/<nome>/`)

Ao final de cada levantamento, o sistema entrega uma pasta limpa e isolada contendo:

| Arquivo | Função |
| :--- | :--- |
| `<nome>.txt` | Registro exato das expressões booleanas aprovadas na execução. |
| `resultados_busca.xlsx` e `.csv` | Planilha formatada e deduplicada, ordenada por `Score_Confianca` e `Ano`. |
| `auditoria_apis.log` | Relatório por consulta, resumo bruto vs. único e diagnóstico automático `E01–E08`. |
| `checkpoint_busca.db` | Base SQLite (`WAL mode`) permitindo retomada segura com `--retomar`. |

### Estrutura das 10 Colunas Exportadas

| # | Coluna | Descrição |
| :---: | :--- | :--- |
| 1 | `ID_Registro` | Identificador único determinístico (`ANO-HASH`). |
| 2 | `Fonte_API` | Indexador que retornou o registro com melhor score. |
| 3 | `Tokens_Capturados` | Termos localizados (`KW:termo`) ou `Match_Indexador` (match externo sem resumo). |
| 4 | `Score_Confianca` | Índice lexical BM25 normalizado (`0.0` a `1.0`). |
| 5 | `Titulo` | Título normalizado do trabalho. |
| 6 | `Autores` | Lista de autores separada por ponto e vírgula. |
| 7 | `Veiculo_Repositorio` | Periódico, evento, editora ou repositório institucional. |
| 8 | `Ano` | Ano de publicação. |
| 9 | `URL` | Link direto ou DOI. |
| 10 | `Query_Origem` | Eixo temático da consulta que capturou o registro. |

---

## 🧪 6. Qualidade, Testes e Reprodutibilidade

Toda a validação do motor é executada **100% offline** via mocks HTTP e dados sintéticos:

~~~bash
pip install -e ".[dev]"
pytest -v
ruff check .
mypy
~~~

- **Rede bloqueada nos testes:** `tests/conftest.py` faz qualquer teste que tente acessar a internet falhar na hora, garantindo que a suíte nunca dependa das APIs reais.
- **Integração contínua:** `.github/workflows/ci.yml` roda a suíte no GitHub Actions (Linux com Python 3.11, 3.12 e 3.13, e Windows) e as checagens `ruff` e `mypy` em cada pull request e em cada push na `master`.
- **Cobertura atual:** `228 passed` validando o contrato comum de todos os conectores (Circuit Breaker, rate limit, `User-Agent` e isolamento de falhas), XML externo lido com `defusedxml` (bloqueio de *billion laughs* e XXE), cada etapa do assistente e cada passo do Construtor Guiado isoladamente, adaptação por indexador (sem jargões ou `NOT` quando ausente), deduplicação híbrida em SQLite, sanitização de Excel/logs, Circuit Breaker anti-bot, proteção de siglas (`ETEC`) e minúsculas no LanguageTool, filtro `NOT`, navegação regressiva com limpeza de checkpoints, preservação de cores ANSI em quadros e fluxo interativo completo.

---

## 🤖 7. Abordagem de IA (Ferramenta vs. Componente)

### (a) IA como Ferramenta no Desenvolvimento

O projeto foi construído com engenharia assistida por IA guiada por **Spec-Driven Development** (`docs/specs/project_spec.md`) e **Harness** (`AGENTS.md`, `.github/skills/` e `.agents/skills/`), sempre com revisão humana e validação por testes, em quatro frentes:

1. **Planejamento e arquitetura:** divisão em módulos (motor genérico separado do tema via `DomainProfile`), operação 100% sem chaves de API (remoção de `CORE` e `Semantic Scholar`) e especificação de entradas, saídas e casos de erro `E01–E08`.
2. **Implementação e refatoração:** conectores para fontes heterogêneas (REST e OAI-PMH) sobre um contrato comum, Construtor Booleano Guiado, adaptação por indexador e deduplicação híbrida.
3. **Geração de testes:** suíte offline com dados sintéticos e mocks HTTP (`pytest`), testes de contrato para todos os conectores e bloqueio de rede durante os testes.
4. **Diagnóstico de falhas em campo (WSL2):** bloqueio anti-bot no `SciELO`, API descontinuada no `BrCris`, conexão recusada no `HAL`, lentidão em IPv6 no `Oasisbr`/`BDTD`, parsing XML do `efetch` no PubMed e correção ortográfica alterando siglas (`ETEC`), que resultaram no catálogo de **18 fontes verificadas**, no detector anti-bot e na proteção de siglas.

### (b) IA como Componente da Solução (Runtime)

Em tempo de execução, **o software não executa LLMs generativos nem realizou treinamento de modelos de Machine Learning** (portanto, não há base de treino, particionamento treino/validação/teste ou hiperparâmetros):

- **Montagem e adaptação de queries (`query_builder.py`, `query_adapter.py`):** lógica determinística e análise combinatória.
- **Pontuação e ranqueamento (`scoring.py`):** algoritmo lexical **BM25** clássico com normalização de acentos e filtro local `NOT`.
- **Deduplicação híbrida (`storage.py`):** correspondência por DOI normalizado, título com e sem subtítulo e similaridade estrutural (`SequenceMatcher`, com pré-filtro vetorizado) em SQLite, sem fundir trabalhos com subtítulos diferentes ou autoria conflitante.
- **Apoio linguístico opcional (`translator.py`):** no Passo 6 do Construtor Guiado, a revisão ortográfica PT-BR consulta o **LanguageTool** (API pública, gratuita e sem chave), preservando siglas e exibindo sugestões para escolha ou união `OR` pelo pesquisador. A tradução PT→EN não faz parte do fluxo atual: para alcançar a literatura internacional, o pesquisador monta também um tema com os descritores em inglês (as funções de tradução por APIs documentadas ficam reservadas para a evolução "Tradução N×N" do roadmap).

---

## 🛡️ 8. Segurança, Ética, Transparência e Limites

- **Privacidade e LGPD:** coleta restrita a metadados bibliográficos públicos, zero segredos no código e sanitização automática de URLs e tokens nos logs (`sanitizar_detalhe`).
- **Polite Scraping:** respeito a intervalos individuais por API (`delays`), `User-Agent` identificável e Circuit Breaker automático.
- **Limites da automação:** o score BM25 é apoio de triagem lexical e não substitui a leitura crítica do pesquisador; sugestões ortográficas e cobertura final dependem de serviços e fontes externas (rastreadas em `auditoria_apis.log`).
- **Validação humana e técnica:** revisão contínua dos códigos gerados, testes de campo em fontes reais, auditoria de aderência entre código e Spec e execução automatizada offline (`pytest -v`).

> Consulte também [`docs/GUIA_E_CASO_DE_USO.md`](docs/GUIA_E_CASO_DE_USO.md) para ver os desafios práticos em linguagem simples e o estudo de caso real auditado (`1.353` registros brutos -> `591` únicos), além de [`docs/ROTEIRO_PITCH.md`](docs/ROTEIRO_PITCH.md) para o roteiro do vídeo de apresentação.

---

## 🚀 9. Potencialidades e Evoluções Futuras

1. **Ampliação de Repositórios Universitários e Bases Gratuitas:** integração escalável de repositórios de universidades federais, estaduais, particulares e *think tanks* via `OAI-PMH` (por UF/esfera/região), além de novas APIs gratuitas (*DBLP*, *OSF Preprints*, *bioRxiv/medRxiv*, *PLOS*).
2. **Paginação REST Configurável:** seleção de profundidade (1 a 5 páginas por query) respeitando *rate limit* para levantamentos censitários (PRISMA).
3. **Coleta OAI-PMH Avançada:** suporte a `resumptionToken` limitado, filtro temporal (`from=`) e avaliação de `NOT` e `Query_Origem` por consulta sem requisições repetidas.
4. **Novo Modelo de Ranqueamento e Auditoria Pós-Entrega:** ponderação por campo (Título > Resumo), cobertura real de blocos `AND`, leitura semântica opcional e aba automática de qualidade no Excel.
5. **Filtros Multidimensionais (Estilo Web of Science / Scopus):** seleção combinada por janelas de anos (`1`, `3`, `5`, `10` anos ou faixa customizada), tipo de documento (artigo, tese, livro, anais, dataset), idioma, status Open Access/PDF (via `Unpaywall`), grande área, país/instituição (ROR), faixa de citações e qualidade mínima de metadados.
6. **Assistente de Prosopografia & Snowballing em 5 Fases (`DomainProfile`):** descoberta de núcleo duro de autores por citação e coautoria, enriquecimento via ORCID/OpenAlex Authors e XML do Currículo Lattes/projetos públicos, extração assistida de taxonomia temática, clusterização de subtemas e varredura exaustiva com perfil JSON desacoplado.

> Veja o detalhamento completo das evoluções planejadas (Expansão Global, Tradução N×N, Paginação/Semáforo, OAI-PMH Exaustivo, Ranqueamento Híbrido, Filtros no Output e Prosopografia) em [`docs/ROADMAP_EXPANSAO_GLOBAL.md`](docs/ROADMAP_EXPANSAO_GLOBAL.md).
