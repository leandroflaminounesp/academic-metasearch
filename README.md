# Motor Federado de Busca Acadêmica (`academic-metasearch`)

Ferramenta computacional modular em Python para consulta simultânea (metabusca) em múltiplos indexadores e repositórios acadêmicos de acesso aberto, orientada por arquivos `.txt` externos de palavras-chave e preparada para extensão temática futura.

* **Trilha de Atuação:** **Trilha de Inovação / Pesquisa** (ferramenta utilitária para apoio à revisão bibliográfica sistemática e pipeline reprodutível de coleta científica).

---

## 1. Problema Resolvido e Relevância
Pesquisadores e estudantes frequentemente precisam repetir manualmente as mesmas buscas em diversas bases acadêmicas (internacionais e brasileiras), enfrentando interfaces incompatíveis, limites de requisição, instabilidade de certificados em repositórios nacionais e grande volume de resultados duplicados ou fora de escopo.

Este projeto resolve esse gargalo unificando a consulta em uma única execução via linha de comando (CLI), com:
* Entrada externa simples em arquivo **`.txt`** (agnóstica de tema);
* Execução concorrente com proteção de **Rate Limit** e **Circuit Breaker**;
* Ranqueamento sintático-semântico via **BM25**;
* Persistência incremental com retomada automática (**SQLite em WAL mode**) e exportação deduplicada para **CSV** e **Excel (`.xlsx`)**.

---

## 2. Arquitetura do Projeto e Espaço Reservado (`DomainProfile`)

O projeto foi refatorado a partir de um protótipo monolítico acoplado a um único tema de pesquisa para uma arquitetura desacoplada:

~~~~text
academic-metasearch/
├── AGENTS.md                        # Harness: regras, limites e proteções para agentes de IA
├── .github/skills/                  # Skills reutilizáveis para agentes no VS Code
├── docs/specs/project_spec.md       # Especificação formal (Spec-Driven Development)
├── data/
│   ├── keywords.example.txt         # Entrada externa de palavras-chave (.txt)
│   └── oai_endpoints.example.txt    # Lista configurável de repositórios OAI-PMH
├── src/metasearch/
│   ├── config.py                    # Leitura segura de variáveis de ambiente (.env)
│   ├── loaders.py                   # Leitores de .txt e interface reservada DomainProfile
│   ├── resilience.py                # Rate limiter, Circuit Breaker, SSL fallback e logs
│   ├── scoring.py                   # Motor BM25 genérico + camada extensível de domínio
│   ├── storage.py                   # Checkpoint SQLite (WAL) e exportação CSV/Excel
│   ├── pipeline.py                  # Orquestrador multi-thread
│   └── connectors/                  # Conectores isolados por base acadêmica
├── tests/                           # Suíte de testes unitários offline (pytest)
├── main.py                          # CLI principal
├── manifest.yaml                    # Manifesto de execução reprodutível
└── requirements.txt                 # Dependências do projeto
~~~~

### Como funciona o desacoplamento temático (Espaço Reservado)
1. **Modo Ferramenta Genérica (Padrão):** O usuário informa apenas um arquivo `.txt` com suas palavras-chave (ou expressões booleanas). O motor extrai os termos e ranqueia os resultados por BM25 sem depender de nenhum tema fixo.
2. **Espaço Reservado (`DomainProfile` / `--profile`):** Caso o pesquisador deseje no futuro acoplar uma **prosopografia** (lista de autores-chave e clusters), pesos ontológicos ou filtros anti-ruído de uma área específica, basta passar um arquivo JSON externo via `--profile`, mantendo o núcleo do buscador intacto.

---

## 3. Auditoria de Conectores e Política de APIs (Gratuitas vs. Removidas)

Durante a refatoração de segurança e viabilidade, todas as APIs foram auditadas:

| Base / Protocolo | Modo de Acesso | Política no Projeto | Observações |
| :--- | :--- | :--- | :--- |
| **Crossref** | 100% Gratuita (sem chave) | **Ativa** | Usa *polite pool* opcional (`ACADEMIC_EMAIL` no `.env`). |
| **Oasisbr / IBICT** | 100% Pública e Gratuita | **Ativa** | Agrega repositórios e BDTD de universidades brasileiras. |
| **SciELO** | 100% Pública e Gratuita | **Ativa** | Busca aberta na coleção científica SciELO. |
| **OAI-PMH** | Protocolo Aberto (sem chave) | **Ativa (Configurável)** | Lista externa em `.txt` — permite plugar repositórios de universidades brasileiras (DSpace/OJS). |
| **OpenAlex** | Gratuita (Híbrida) | **Ativa (Sem chave padrão)** | Funciona sem chave para buscas leves; aceita `OPENALEX_API_KEY` gratuita no `.env` para maior cota diária. Faz *fallback* automático caso a chave falhe. |
| **Semantic Scholar** | Gratuita (Híbrida) | **Ativa (Sem chave padrão)** | Funciona sem chave no pool compartilhado; aceita `S2_API_KEY` gratuita opcional no `.env`. O cabeçalho `x-api-key` só é enviado quando a chave existe. |
| **SerpApi / Google Scholar** | Comercial / Paga | **Removida** | Excluída por depender de chave paga. |
| **Scopus / CORE** | Acordo Institucional / Chave | **Removida** | Excluídas para garantir execução livre sem acordos fechados. |

---

## 4. Instalação e Execução (Linux / WSL Ubuntu)

~~~~bash
# 1. Criar e ativar ambiente virtual isolado
python3 -m venv .venv
source .venv/bin/activate

# 2. Instalar dependências
pip install -r requirements.txt

# 3. (Opcional) Configurar e-mail de cortesia ou chaves gratuitas
cp .env.example .env

# 4. Executar com o arquivo .txt de exemplo
python main.py --keywords data/keywords.example.txt
~~~~

### Exemplos de uso da CLI
~~~~bash
# Rodar apenas nas bases 100% sem chave (sem OpenAlex/Semantic Scholar e sem OAI)
python main.py --keywords minhas_palavras.txt --apis crossref scielo oasisbr --no-oai

# Rodar apenas em Crossref e OpenAlex salvando em pasta personalizada
python main.py --keywords minhas_palavras.txt --apis crossref openalex --output-dir output_teste

# Ver todas as opções disponíveis
python main.py --help
~~~~

### Formato do arquivo `.txt` de entrada
~~~~text
# Linhas com '#' e linhas em branco são ignoradas
CIENCIA_ABERTA | "open science" AND "reproducibility"
"inteligência artificial" AND "educação superior"
~~~~

---

## 5. Qualidade, Testes e Reprodutibilidade

Os testes unitários estão em `tests/` e rodam **100% offline**, utilizando dados sintéticos e *mocks* HTTP (`unittest.mock`) para não consumir cotas nem depender de conexão externa:

~~~~bash
pytest -v
~~~~

Os testes validam:
* Leitura, sanitização e tratamento de erros de arquivos `.txt` (`test_loaders.py`);
* Pontuação BM25 genérica, camada reservada `DomainProfile` e escudo anti-ruído (`test_scoring.py`);
* *Circuit Breaker*, detecção de bloqueio anti-bot, fallback SSL e mascaramento de tokens em logs (`test_resilience.py`);
* Conectores com JSON/XML sintéticos, ausência de `x-api-key` quando vazia, deduplicação em SQLite WAL e retomada via checkpoint (`test_connectors_and_storage.py`).

A reprodutibilidade da execução também está documentada em `manifest.yaml` e `requirements.txt`.

---

## 6. Abordagem de IA (Ferramenta vs. Componente)

* **IA como Ferramenta de Desenvolvimento:** Agentes de IA (guiados por `docs/specs/project_spec.md`, `AGENTS.md` e `.github/skills/`) foram utilizados no planejamento arquitetural, desacoplamento do código legado monolítico, remoção de credenciais expostas, geração da suíte de testes unitários com *mocks* e documentação técnica.
* **IA na Solução (Componente):** **Não há modelo de Machine Learning treinado nem chamadas a LLMs em tempo de execução.** A classificação e o ranqueamento dos trabalhos são executados por um algoritmo determinístico de recuperação de informação (**BM25** + regras configuráveis de desambiguação em janela), garantindo transparência total, explicabilidade dos *tokens* capturados (`Tokens_Capturados`) e reprodutibilidade sem custo de inferência.

---

## 7. Aspectos Éticos, Segurança e LGPD

1. **Proteção de Credenciais:** Todas as chaves de API e e-mails foram removidos do código-fonte. Variáveis opcionais são lidas exclusivamente de `.env` (ignorado pelo `.gitignore`), e logs de auditoria mascaram eventuais tokens (`api_key=***`).
2. **Privacidade e LGPD:** A ferramenta coleta apenas metadados bibliográficos públicos de publicações científicas (título, resumo, autoria acadêmica pública, veículo, ano e DOI/URL), sem tratamento de dados pessoais sensíveis.
3. **Polite Scraping e Limites da Automação:** Cada conector respeita intervalos mínimos entre requisições (*rate limiting*) e possui *Circuit Breaker* automático para interromper chamadas em caso de bloqueios (`401`/`403`/`429`). A ferramenta apoia a triagem bibliográfica inicial e **não substitui a leitura crítica e validação pelo pesquisador humano**.
4. **Verificação Humana do Código Gerado por IA:** Todo código refatorado com auxílio de IA foi inspecionado módulo a módulo e validado via execução de `pytest -v` e execução controlada da CLI.

---

## 8. Guia Prático para Usuários Finais (Sem Mexer no Código)

Para entregar esta ferramenta a outro pesquisador (via GitHub ou `.zip`), consulte o arquivo autoexplicativo **`COMECAR_AQUI_BUSCA.txt`**. Ele contém:
1. Passo a passo de instalação do ambiente (`.venv` + `requirements.txt`) no Windows (CMD/PowerShell) e Linux/Mac;
2. Manual de construção de buscas booleanas e "dorks" acadêmicos (`"frase exata"`, `AND`, `OR`, `NOT`, parênteses e buscas bilíngues);
3. Exemplos práticos de como executar novas buscas em pastas separadas (`--output-dir`).
