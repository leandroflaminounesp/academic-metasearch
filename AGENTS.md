# AGENTS.md — Diretrizes de Desenvolvimento do Projeto

Este arquivo define as regras de arquitetura, escopo, segurança e qualidade para qualquer evolução deste repositório.

## 1. Visão Geral e Princípio Arquitetural

- **Projeto:** Motor Federado de Busca Acadêmica (`academic-metasearch`).
- **Princípio central (Separação entre Motor e Domínio):** o núcleo em `src/metasearch/` é genérico e agnóstico de tema.
- **Isolamento de pesquisas:** descritores são gerados por pesquisa dentro de `pesquisas/<nome>/<nome>.txt` (via Construtor Guiado ou edição manual), mantendo `DESCRITORES_MODELO.txt` como modelo raiz protegido.
- **Extensão temática:** perfis específicos (prosopografias, listas de autores ou ontologias) não devem ser acoplados aos conectores; devem usar `DomainProfile` em `scoring.py` e `loaders.py`.

## 2. Limites de Escopo

1. Apenas fontes **100% abertas, gratuitas e sem exigência de chave de API** (APIs REST abertas ou repositórios `OAI-PMH`).
2. Não acoplar listas temáticas fixas dentro de `src/metasearch/`.
3. Manter contratos de entrada e saída alinhados com `docs/specs/project_spec.md`.
4. Preservar a modularidade (`config`, `loaders`, `resilience`, `scoring`, `storage`, `connectors`, `translator`, `query_builder`, `query_adapter`, `pipeline`, `interactive`, `cli`).

## 3. Segurança, Privacidade e Ética (LGPD)

1. **Zero segredos no código:** nunca gravar chaves ou dados pessoais reais no código ou nos testes.
2. **Proteção de logs:** sanitizar mensagens de erro e nunca expor credenciais.
3. **Conformidade LGPD:** coleta restrita a metadados bibliográficos públicos (título, resumo, autoria acadêmica pública, veículo, ano, DOI/URL).
4. **Polite Scraping:** respeitar `rate_limit` por API, `User-Agent` identificável e o Circuit Breaker em `resilience.py`.

## 4. Qualidade e Testes Obrigatórios

- Toda alteração deve ser acompanhada por testes offline em `tests/` executáveis via `pytest -v`.
- **Testes nunca devem fazer chamadas HTTP reais** — usar `unittest.mock` e dados sintéticos.

## 5. Skills do Harness (`.github/skills/` e `.agents/skills/`)

Para tarefas recorrentes, o repositório versiona dois conjuntos complementares de playbooks especializados:

### Skills Base de Engenharia (`.github/skills/`)

1. `add-oai-connector` — Inclusão de repositórios OAI-PMH via `.txt` ou novas APIs REST 100% abertas sem chaves.
2. `domain-profile-hook` — Extensão de perfis temáticos ou prosopográficos externos via `DomainProfile` JSON sem acoplar temas ao motor.
3. `synthetic-pytest` — Criação de testes unitários offline em `pytest` com dados sintéticos e mocks HTTP.

### Skills Operacionais, Auditoria e Estratégia (`.agents/skills/`)

1. `academic-connector-builder` — Registro completo de conectores na taxonomia (`CONECTORES_DISPONIVEIS`, `SUBGRUPOS_CONECTORES`, `INDEXER_SPECS`).
2. `resilience-and-audit-guard` — Detecção anti-bot HTML, sanitização LGPD e diagnóstico `E01–E08` em `auditoria_apis.log`.
3. `offline-qa-and-spec-sync` — Conferência de coerência entre código, Spec, `manifest.yaml`, `README.md` e `pytest -v`.
4. `research-search-modes` — Apoio metodológico aos modos de busca (Focalizado, Híbrido PT+EN e Completo) e leitura pós-busca.

## 6. Autoria e Histórico do Repositório

1. **Autoria única do mantenedor:** todo commit é registrado como `leandroflaminounesp <334751280+leandroflaminounesp@users.noreply.github.com>` (autor e committer), sem linhas `Co-Authored-By`, links de sessão ou assinaturas de ferramentas na mensagem. O mesmo vale para títulos e descrições de pull requests.
2. **Documentação só do projeto:** mudanças aparecem apenas como o estado atual do projeto em `README.md`, Spec, `manifest.yaml`, guias e skills. Não criar relatórios de auditoria, históricos de alterações por ferramenta nem textos sobre quem fez a alteração.
3. **Branches de trabalho são temporários:** depois de integrados à `master`, o branch remoto é apagado.
