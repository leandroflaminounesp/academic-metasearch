---
name: academic-connector-builder
description: Padrão para implementar ou manter conectores de APIs acadêmicas 100% gratuitas e sem chave de API no academic-metasearch.
---
# Skill: Construtor de Conectores Abertos

## Quando usar
Ao adicionar um novo indexador REST/OAI-PMH ou ajustar um conector existente em `src/metasearch/connectors/`.

## Regras obrigatórias
1. Verificar que a fonte é 100% aberta e não exige `api_key`, token pago ou autenticação privada.
2. Usar `resilience.deve_executar_api(NOME_API)`, `resilience.respeitar_rate_limit(...)` e `requisicao_resiliente(...)`.
3. Definir `User-Agent` via `settings.user_agent` e adaptar queries livres com `limpar_query_para_busca_livre` quando a API não suportar operadores booleanos.
4. Normalizar registros via `scoring.avaliar_e_formatar_registro(...)` preservando apenas metadados bibliográficos públicos.
5. Registrar o conector em `connectors/__init__.py` (`CONECTORES_DISPONIVEIS`, `BASES_ATIVAS_PADRAO`, `SUBGRUPOS_CONECTORES`) e em `query_adapter.py` (`INDEXER_SPECS`).
6. Criar testes unitários offline em `tests/` usando `unittest.mock` e payloads sintéticos.
