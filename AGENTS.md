# AGENTS.md — Harness de Desenvolvimento Assistido por IA

Este arquivo define as regras, os limites de escopo e as diretrizes de segurança e qualidade que qualquer agente de IA (GitHub Copilot, Codex, Claude, etc.) deve obedecer ao trabalhar neste repositório.

## 1. Visão Geral e Princípio Arquitetural
- Projeto: **Motor Federado de Busca Acadêmica** (`academic-metasearch`).
- Princípio central: **Separação entre Motor e Domínio**. O núcleo em `src/metasearch/` deve permanecer 100% genérico.
- Palavras-chave devem ser lidas exclusivamente de arquivos `.txt` externos (`loaders.py`).
- Lógicas temáticas específicas (como prosopografias, listas de autores ou ontologias de áreas específicas) NÃO devem ser inseridas diretamente nos conectores ou no orquestrador; devem utilizar a interface reservada `DomainProfile` em `scoring.py` / `loaders.py`.

## 2. Limites de Escopo para Agentes
1. **NÃO adicionar APIs pagas ou fechadas** (ex.: SerpApi, Scopus, Web of Science, Google Scholar scraping não oficial) sem solicitação explícita e documentação na spec.
2. **NÃO acoplar listas fixas de autores, projetos ou vocabulários de pesquisa específica** dentro de `src/metasearch/`.
3. **NÃO alterar contratos de entrada (`.txt`) ou formato de saída (`.db`/`.csv`/`.xlsx`)** sem atualizar primeiro `docs/specs/project_spec.md`.
4. **Manter funções pequenas e testáveis**, respeitando a divisão de módulos (`config`, `loaders`, `resilience`, `scoring`, `storage`, `connectors`, `pipeline`).

## 3. Regras Rígidas de Segurança, Privacidade e Ética (LGPD)
1. **Zero segredos no código:** É proibido escrever chaves de API, tokens, senhas ou e-mails pessoais reais como valores padrão no código Python ou em arquivos de teste. Use apenas `os.getenv(...)` lido de `.env` local.
2. **Proteção de logs:** Logs de auditoria e mensagens de erro nunca devem imprimir headers de autenticação (`x-api-key`) nem URLs com `api_key=...`.
3. **Conformidade LGPD e Ética:** O sistema coleta exclusivamente metadados bibliográficos públicos de produção acadêmica (título, resumo, autoria acadêmica pública, veículo, ano, DOI/URL). Não coletar nem inferir dados pessoais sensíveis (CPF, contatos privados, dados financeiros).
4. **Respeito às fontes (Polite Scraping):** Todo conector novo deve respeitar `rate_limit` por API, `User-Agent` identificável e estar subordinado ao *Circuit Breaker* em `resilience.py`.

## 4. Qualidade, Testes e Verificação Obrigatória
- Toda alteração de lógica deve ser acompanhada ou validada por testes unitários em `tests/` executáveis via `pytest`.
- **Testes nunca devem fazer requisições HTTP reais** nem depender de chaves de API. Utilize *mocks* (`unittest.mock`) e dados sintéticos mínimos.
- Antes de concluir qualquer tarefa, o agente deve garantir que `pytest` passa integralmente.
