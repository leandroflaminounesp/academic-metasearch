# Motor Federado de Busca Acadêmica (`academic-metasearch`)

Ferramenta computacional modular em Python para consulta simultânea (metabusca) em múltiplos indexadores e repositórios acadêmicos **100% gratuitos e sem exigência de chave de API**, orientada por arquivos `.txt` externos de palavras-chave e organizada em blocos por área.

* **Trilha de Atuação:** **Trilha de Pesquisa** (pipeline científico reprodutível para apoio à revisão bibliográfica sistemática).

---

## 1. Problema Resolvido e Relevância
Pesquisadores e estudantes frequentemente precisam repetir manualmente as mesmas buscas em diversas bases acadêmicas (internacionais e brasileiras), enfrentando interfaces incompatíveis, limites de requisição, instabilidade de certificados em repositórios nacionais e grande volume de resultados duplicados.

Este projeto resolve esse gargalo unificando a consulta em uma única execução via linha de comando (CLI), com:
* Entrada externa simples em arquivo **`.txt`** (agnóstica de tema);
* Organização inteligente por **blocos** (`--bloco geral`, `saude`, `educacao`, `preprints`, `dados`, `brasil`, `todos`);
* Execução concorrente com proteção de **Rate Limit** e **Circuit Breaker**;
* Ranqueamento sintático-semântico via **BM25**;
* Persistência incremental com retomada automática (**SQLite em WAL mode**) e exportação deduplicada (10 colunas) para **CSV** e **Excel (`.xlsx`)**.

---

## 2. Arquitetura do Projeto

~~~~text
academic-metasearch/
├── AGENTS.md                        # Harness: regras, limites e proteções para agentes de IA
├── .github/skills/                  # Skills reutilizáveis para agentes no VS Code
├── docs/specs/project_spec.md       # Especificação formal (Spec-Driven Development)
├── data/
│   ├── keywords.example.txt         # Entrada externa de palavras-chave (.txt)
│   └── oai_endpoints.example.txt    # Repositórios OAI-PMH multidisciplinares configuráveis
├── src/metasearch/
│   ├── config.py                    # Configurações, delays e leitura segura de .env
│   ├── loaders.py                   # Leitores de .txt, adaptação de queries e DomainProfile
│   ├── resilience.py                # Rate limiter, Circuit Breaker, SSL fallback e logs
│   ├── scoring.py                   # Motor BM25 genérico + camada extensível de domínio
│   ├── storage.py                   # Checkpoint SQLite (WAL) e exportação CSV/Excel (10 colunas)
│   ├── pipeline.py                  # Orquestrador multi-thread com barra de progresso e ETA
│   └── connectors/                  # Conectores isolados por base acadêmica gratuita
├── tests/                           # Suíte de testes unitários offline (pytest)
├── main.py                          # CLI principal
├── manifest.yaml                    # Manifesto de execução reprodutível
└── requirements.txt                 # Dependências do projeto
~~~~

---

## 3. Organização das Indexações por Blocos (100% Gratuitas)

### Bloco 1 — Núcleo Geral Multidisciplinar (`--bloco geral`, ativo por padrão)
Fontes estáveis, rápidas e 100% abertas sem exigência de chave:
* **Globais:** `openalex`, `crossref`, `doaj`, `openaire`
* **Brasil e América Latina:** `oasisbr` (IBICT), `bdtd` (IBICT Teses/Dissertações), `la_referencia`
* **OAI-PMH configurável:** `REPOSITORIO_UNESP`, `REPOSITORIO_IPEA`, `RBI_UNICAMP`, `REDALYC`, `CLACSO`, `DIALNET`

### Bloco 2 — Blocos Especializados / Opcionais (`--bloco ...`)
Acionáveis sob demanda sem poluir buscas gerais:
* **`--bloco saude`**: adiciona `europe_pmc` (Saúde, Medicina e Ciências da Vida)
* **`--bloco educacao`**: adiciona `eric` (Educação e Ensino)
* **`--bloco preprints`**: `arxiv`, `hal`, `openaire`
* **`--bloco dados`**: `datacite` (Datasets e DOIs abertos), `openaire`
* **`--bloco brasil`**: `oasisbr`, `bdtd`, `la_referencia`, `scielo`
* **`--bloco extras` / `--bloco todos`**: inclui `semantic_scholar` (sujeito a limite `429` sem chave opcional) e `scielo` (sujeito a proteção anti-bot do portal)

### Bloco 3 — Excluídas do Projeto
APIs pagas (`SerpApi`), fechadas/institucionais (`Scopus`), com chave obrigatória (`CORE`, `IEEE`, `Google Books`), scraping com risco jurídico/ToS (`LibGen`, `Sci-Hub`, `Lattes`) e fontes não-acadêmicas (`YouTube`).

---

## 4. Instalação e Execução

~~~~bash
# 1. Criar e ativar ambiente virtual isolado (Linux/WSL/Mac)
python3 -m venv .venv
source .venv/bin/activate

# 2. Instalar dependências
pip install -r requirements.txt

# 3. (Opcional) Configurar e-mail de cortesia ou chaves gratuitas opcionais
cp .env.example .env

# 4. Executar o Núcleo Geral padrão
python main.py --keywords data/keywords.example.txt
~~~~

### Exemplos de uso da CLI
~~~~bash
# Buscar no Núcleo Geral rápido (sem OAI-PMH)
python main.py --keywords minhas_palavras.txt --bloco geral --no-oai

# Buscar na área da Saúde (inclui Europe PMC)
python main.py --keywords saude.txt --bloco saude --output-dir output_saude

# Buscar na área de Educação (inclui ERIC)
python main.py --keywords educacao.txt --bloco educacao --output-dir output_educacao

# Gerar um novo .txt modelo autoexplicativo
python main.py --gerar-txt minha_pesquisa.txt
~~~~

---

## 5. Colunas Exportadas (CSV e Excel)
A planilha final contém exatamente **10 colunas**:
`ID_Registro` | `Fonte_API` | `Tokens_Capturados` | `Score_Confianca` | `Titulo` | `Autores` | `Veiculo_Repositorio` | `Ano` | `URL` | `Query_Origem`

---

## 6. Qualidade, Testes, IA e Ética (LGPD)
* **Testes offline (`pytest -v`):** validam leitores, BM25, resiliência, blocos e conectores com dados sintéticos e *mocks* HTTP (`unittest.mock`).
* **IA como Ferramenta vs. Componente:** A IA atuou apenas como ferramenta de desenvolvimento guiada por `AGENTS.md`, `.github/skills/` e `docs/specs/project_spec.md`. Não há LLM/ML em execução: o ranqueamento é determinístico via **BM25**.
* **Segurança e LGPD:** Zero credenciais no código, logs mascarados e coleta restrita a metadados bibliográficos públicos.
