# Motor Federado de Busca Acadêmica (`academic-metasearch`)

Ferramenta computacional modular em Python para metabusca simultânea em **23 fontes científicas 100% gratuitas e sem exigência de chave de API** (17 indexadores de busca direta + 6 repositórios universitários via OAI-PMH), equipada com **Construtor Booleano Guiado no terminal**, revisão gramatical, tradução paralela opcional para o Inglês, adaptação automática por indexador e exportação estruturada em **Excel (`.xlsx`)**, **CSV** e **Log de Auditoria**.

---

## 1. Visão Geral e Propósito
Realizar revisões bibliográficas exige repetir buscas em diversas plataformas nacionais e internacionais, lidar com sintaxes incompatíveis entre portais, limites diferentes de caracteres e centenas de registros duplicados.

O **`academic-metasearch`** unifica todo esse processo em um assistente interativo no terminal:
* Conduz a montagem booleana passo a passo (sem exigir conhecimento prévio de operadores, com geração combinatória e proteção contra perda de buscas);
* Realiza correção ortográfica/acentuação em Português (preservando siglas como `ETEC`, `BNDES`, `UFSM`) e sugere **Lista Paralela Traduzida para o Inglês** via APIs públicas gratuitas;
* Adapta e pré-visualiza a query enviada para cada indexador respeitando seus limites;
* Deduplica e entrega tudo organizado em uma pasta exclusiva (`pesquisas/<nome>/`) com planilha Excel formatada, CSV e relatório completo de auditoria.

---

## 2. Instalação e Execução

**Pré-requisito:** Python **3.11+** instalado no computador.

### Passo 1 — Clonar, criar ambiente virtual e instalar dependências (1ª vez)

**Windows (PowerShell ou CMD):**
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**Linux, macOS ou WSL (Ubuntu):**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Passo 2 — Iniciar o Motor de Busca
Com o ambiente `.venv` ativado na raiz do projeto, execute:
```bash
python main.py
```

O assistente interativo verifica automaticamente sua conexão com a internet e conduz pelas etapas:
1. **Seleção unificada de grupos, subgrupos ou bases individuais** (com filtragem numérica simples de todas as fontes ativas);
2. **Identificação da pesquisa** (cria `pesquisas/<nome>/` com tudo isolado e sempre iniciado do zero);
3. **Identificação acadêmica opcional** (e-mail institucional para *Polite Pool*);
4. **Definição das buscas** pelo **Construtor Guiado no Terminal** (ou pelo **Modo Avançado** editando `<nome>.txt`);
5. **Pré-visualização por indexador** (com opção de editar/excluir buscas geradas ou personalizar um indexador específico antes de disparar).

---

## 3. Fontes Integradas por Grupos e Subgrupos (Zero Chaves de API)

| Grupo | Subgrupos / Escopo | Fontes incluídas |
| :--- | :--- | :--- |
| **`[1] geral`** *(9 bases)* | `1a` Globais Abertas / `1b` Brasil & LatAm | `openalex`, `crossref`, `doaj`, `openaire`, `zenodo`, `dataverse`, `la_referencia`, `bdtd`, `oasisbr` |
| **`[2] brasil`** *(2 subgrupos)* | `2a` Portais Nacionais/LatAm / `2b` Repositórios OAI-PMH | `bdtd`, `oasisbr`, `brcris`, `la_referencia`, `scielo` + `REPOSITORIO_UNESP`, `REPOSITORIO_IPEA`, `RBI_UNICAMP`, `REDALYC`, `CLACSO`, `DIALNET` |
| **`[3] saude`** *(4 bases)* | `3a` Saúde & Biomedicina / `3b` Apoio | `pubmed`, `europe_pmc`, `openalex`, `doaj` |
| **`[4] educacao`** *(5 bases)* | `4a` Educação / `4b` Apoio Aberto | `eric`, `openalex`, `doaj`, `bdtd`, `oasisbr` |
| **`[5] exatas`** *(4 bases)* | `5a` Preprints & Datasets / `5b` Apoio | `arxiv`, `hal`, `datacite`, `openalex` |
| **`[6] todos`** *(23 fontes)* | Todas as 17 bases diretas + 6 OAI-PMH | Varredura completa unificada |

---

## 4. Estrutura do Projeto

```text
academic-metasearch/
├── main.py                              # Ponto de entrada principal (assistente interativo e CLI)
├── DESCRITORES_MODELO.txt               # Modelo raiz de referência com tabela de limites dos indexadores
├── manifest.yaml                        # Manifesto de execução e metadados do projeto
├── requirements.txt                     # Dependências Python enxutas
├── AGENTS.md                            # Regras de arquitetura, segurança e qualidade
├── docs/specs/project_spec.md           # Especificação técnica do sistema
├── data/
│   ├── keywords.example.txt             # Exemplo enxuto de descritores
│   └── oai_endpoints.example.txt        # Lista configurável de repositórios universitários OAI-PMH
├── src/metasearch/
│   ├── config.py                        # Timeouts, delays e variáveis de execução
│   ├── loaders.py                       # Leitores .txt, validação de nomes e modelo de descritores
│   ├── translator.py                    # Correção ortográfica PT-BR (LanguageTool) e tradução PT->EN em cascata
│   ├── query_builder.py                 # Construtor Booleano Guiado com análise combinatória e esgotamento
│   ├── query_adapter.py                 # Adaptação de queries e limites individuais por indexador
│   ├── resilience.py                    # Verificação de rede, rate limit, Circuit Breaker e log alinhado
│   ├── scoring.py                       # Pontuação lexical BM25 (normalização de acentos e filtro NOT)
│   ├── storage.py                       # Deduplicação em SQLite (WAL) e exportação CSV/Excel formatado
│   ├── pipeline.py                      # Orquestrador paralelo multi-thread com progresso por query
│   ├── interactive.py                   # Fluxo interativo guiado e pré-visualização por indexador
│   └── connectors/                      # 17 conectores REST isolados + módulo OAI-PMH paralelo
└── tests/                               # Suíte de testes unitários offline (pytest)
```

---

## 5. Saídas Geradas (`pesquisas/<nome>/`)
* **`resultados_busca.xlsx` e `resultados_busca.csv`** — tabela consolidada com **10 colunas**:
  1. `ID_Registro`: identificador único (`ANO-HASH`).
  2. `Fonte_API`: base que retornou o registro com melhor score.
  3. `Tokens_Capturados`: descritores localizados no título/resumo (`KW:termo`) ou `Match_Indexador` (quando a base encontrou o texto completo/tag sem retornar o termo no título/resumo).
  4. `Score_Confianca`: índice lexical BM25 (`0.0` a `1.0`).
  5. `Titulo` | 6. `Autores` | 7. `Veiculo_Repositorio` | 8. `Ano` | 9. `URL` | 10. `Query_Origem` (eixo da busca).
* **`auditoria_apis.log`** — relatório alinhado por consulta e resumo final com totais brutos, únicos e erros.
* **`<nome>.txt`** — registro exato das expressões booleanas aprovadas na pesquisa.

---

## 6. Qualidade, Testes e Conformidade (LGPD)
Para validar integralmente o sistema sem depender de internet (via *mocks* HTTP e dados sintéticos):
```bash
pytest -v
```
* **Privacidade e Ética:** coleta restrita a metadados bibliográficos públicos, zero credenciais no código e logs sanitizados.

---

## 7. Potencialidades e Adaptações Futuras
A arquitetura modular foi preparada para expansões futuras sem reescrever o motor central:
1. **Ampliação de Repositórios Universitários e Bases Gratuitas:** inclusão em massa de repositórios de universidades federais, estaduais, particulares e *think tanks* via `OAI-PMH` (organizados por esfera, UF e região), além de novas APIs abertas gratuitas (*DBLP*, *OSF Preprints*, *bioRxiv/medRxiv*, *PLOS*).
2. **Novo Modelo de `Score_Confianca` e Avaliação Pré-Entrega do *Output*:** aperfeiçoamento do ranqueamento (peso maior no Título, verificação de cobertura real de blocos `AND`, testes dedicados de ordenação) e criação de uma etapa automática de auditoria/qualidade sobre a planilha gerada antes da entrega ao pesquisador.
3. **Perfis Temáticos Externos (`DomainProfile`):** acoplamento via JSON para redes de autores (prosopografia), vocabulários controlados e filtros anti-ruído específicos.
