# Roteiro Executivo de Apresentação e Demonstração (6 a 7 minutos)

Guia estruturado para apresentação técnica e demonstração funcional do `academic-metasearch` (**Trilha de Pesquisa**).

---

## 1. Contexto, Problema e Propósito — *~1 min*

- **Problema real:** na pesquisa acadêmica (como em revisões bibliográficas na Unesp e em outras instituições), o levantamento de literatura exige repetir buscas em dezenas de bases nacionais e internacionais, lidar com sintaxes incompatíveis, limites diferentes de caracteres, barreira do inglês e centenas de duplicatas manuais.
- **Solução proposta:** o `academic-metasearch`, um motor federado em Python que consulta **18 fontes científicas 100% abertas e gratuitas** (14 APIs REST + 4 repositórios OAI-PMH como UNESP, IPEA, UNICAMP e DIALNET) sem exigir nenhuma chave de API.

---

## 2. Especificação e Arquitetura (`docs/specs/project_spec.md`) — *~1 min 30s*

- **Desenvolvimento guiado por especificação (SDD):** definição clara de entradas (Construtor Guiado em 7 etapas ou `.txt`), processamento concorrente, saída padronizada em **10 colunas** (`resultados_busca.xlsx` e `.csv`) e isolamento completo por pesquisa (`pesquisas/<nome>/`) preservando `DESCRITORES_MODELO.txt`.
- **Casos de erro conversando com a auditoria:** a taxonomia `E01–E08` da especificação é emitida automaticamente na seção final do `auditoria_apis.log`, orientando o pesquisador sobre como agir em bloqueios anti-bot, timeouts ou buscas restritivas.

---

## 3. Harness (`AGENTS.md`, `.github/skills/` e `.agents/skills/`) — *~1 min 30s*

- **Constituição do projeto (`AGENTS.md`):** impõe separação entre o núcleo genérico (`src/metasearch/`) e perfis temáticos (`DomainProfile`), proíbe chaves pagas ou dados pessoais (LGPD) e exige testes 100% offline.
- **Playbooks especializados (Skills):**
  - `.github/skills/` (3 skills base de engenharia): `add-oai-connector`, `domain-profile-hook` e `synthetic-pytest`.
  - `.agents/skills/` (4 skills operacionais e metodológicas): `academic-connector-builder`, `resilience-and-audit-guard`, `offline-qa-and-spec-sync` e `research-search-modes` (estratégias focalizada, híbrida PT+EN e completa).

---

## 4. Abordagem de IA e Desafios Reais Superados — *~1 min*

- **IA como ferramenta de engenharia:** usada no planejamento modular, criação de conectores heterogêneos, diagnóstico de falhas reais em campo (bloqueio Cloudflare no SciELO, API descontinuada no BrCris, timeout IPv6 em Oasisbr/BDTD, proteção de siglas como `ETEC` no LanguageTool) e construção de testes de regressão.
- **Execução determinística (runtime):** o motor não utiliza LLMs nem treinamento de ML. O ranqueamento usa **BM25 lexical determinístico**, e apenas a revisão ortográfica e tradução opcionais consultam APIs públicas gratuitas sempre com revisão e aprovação humana.

---

## 5. Qualidade, Testes, Ética e Segurança — *~1 min*

- **Reprodutibilidade:** instalação com `pip install -e .` (`pyproject.toml`), `.gitignore` higienizando o repositório, `manifest.yaml` alinhado (`1.5.0`), **224 testes unitários offline** (`pytest -v` com `unittest.mock`, dados sintéticos e rede bloqueada) e integração contínua no GitHub Actions.
- **Ética e segurança:** zero segredos hardcoded, coleta restrita a metadados bibliográficos públicos (LGPD), sanitização automática de logs, rate limit/Circuit Breaker e transparência explícita sobre limites da automação.

---

## 6. Caso de Uso Real e Resultados Obtidos — *~1 min*

- **Execução auditada (`inovação_em_defesa`):** bloco `geral` com 9 fontes, 52 queries combinadas (PT + EN) concluídas em `11m56s`.
- **Números reais:** **1.353 registros brutos** consolidados em **591 registros únicos** (**762 duplicatas eliminadas — 56,3%**), com o diagnóstico `E03` atuando ao vivo em 2 timeouts iniciais do OpenAIRE (que recuperou e entregou 310 registros) e análise transparente das limitações observadas na planilha.
