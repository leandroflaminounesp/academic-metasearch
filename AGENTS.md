# AGENTS.md — Diretrizes de Desenvolvimento do Projeto

Este arquivo define as regras de arquitetura, escopo, segurança e qualidade para qualquer evolução deste repositório.

## 1. Visão Geral e Princípio Arquitetural
- Projeto: **Motor Federado de Busca Acadêmica** (`academic-metasearch`).
- Princípio central: **Separação entre Motor e Domínio**. O núcleo em `src/metasearch/` é genérico e agnóstico de tema.
- Descritores de pesquisa são gerados por pesquisa dentro de `pesquisas/<nome>/<nome>.txt` (via Construtor Guiado ou edição manual) mantendo `DESCRITORES_MODELO.txt` como modelo raiz protegido.
- Perfis temáticos específicos (prosopografias, listas de autores ou ontologias) não devem ser acoplados aos conectores; devem usar `DomainProfile` em `scoring.py` / `loaders.py`.

## 2. Limites de Escopo
1. **Apenas fontes 100% abertas, gratuitas e sem exigência de chave de API** (APIs REST abertas ou repositórios `OAI-PMH`).
2. **Não acoplar listas temáticas fixas** dentro de `src/metasearch/`.
3. **Manter contratos de entrada e saída** alinhados com `docs/specs/project_spec.md`.
4. **Preservar a modularidade** (`config`, `loaders`, `resilience`, `scoring`, `storage`, `connectors`, `translator`, `query_builder`, `query_adapter`, `pipeline`, `interactive`).

## 3. Segurança, Privacidade e Ética (LGPD)
1. **Zero segredos no código:** nunca gravar chaves ou dados pessoais reais no código ou testes.
2. **Proteção de logs:** sanitizar mensagens de erro e nunca expor credenciais.
3. **Conformidade LGPD:** coleta restrita a metadados bibliográficos públicos (título, resumo, autoria acadêmica pública, veículo, ano, DOI/URL).
4. **Polite Scraping:** respeitar `rate_limit` por API, `User-Agent` identificável e o *Circuit Breaker* em `resilience.py`.

## 4. Qualidade e Testes Obrigatórios
- Toda alteração deve ser acompanhada por testes offline em `tests/` executáveis via `pytest -v`.
- **Testes nunca devem fazer chamadas HTTP reais** — usar `unittest.mock` e dados sintéticos.

## 5. Skills do Harness (`.agents/skills/`)
Para tarefas recorrentes, o agente segue playbooks especializados versionados no repositorio:
1. `academic-connector-builder` — Padrao para criar/manter conectores abertos sem chave e registra-los.
2. `resilience-and-audit-guard` — Deteccao anti-bot HTML, sanitizacao LGPD e diagnostico E01-E08 na auditoria.
3. `offline-qa-and-spec-sync` — Conferencia entre codigo, Spec, manifesto, README e execucao de `pytest -v`.
4. `research-search-modes` — Apoio metodologico a estrategias de busca (Focalizada, Hibrida PT+EN e Completa) e leitura do log.