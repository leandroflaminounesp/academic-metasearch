---
name: academic-connector-builder
description: Padrão para implementar ou manter conectores de APIs acadêmicas 100% gratuitas e sem chave de API no academic-metasearch.
---
# Skill: Construtor de Conectores Abertos

## Quando usar
Ao adicionar um novo indexador REST/OAI-PMH ou ajustar um conector existente em `src/metasearch/connectors/`.

## Regras obrigatórias
1. Verificar que a fonte é 100% aberta e não exige `api_key`, token pago ou autenticação privada.
2. Construir o conector sobre `connectors/base.py`, que já garante Circuit Breaker (`deve_executar_api`), rate limit (`respeitar_rate_limit` com `settings.delays[<chave>]`), `User-Agent`, requisição resiliente e isolamento de exceções no log E01–E08. **Não** chamar `requisicao_resiliente`/`requests` direto no conector (há teste que impede).
   - Fonte de uma requisição só: declarar `FONTE = FonteRest(nome_api, url, delay_key, delay_padrao, extrair_itens, mapear_item, ...)` e chamar `consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)`. Use `exigir_json=True` para portais que devolvem HTML anti-bot com HTTP 200 e `nivel_falha_http="AVISO"` quando a indisponibilidade for esperada.
   - Fonte com várias etapas (rotas alternativas, busca + detalhamento, fallback): `executar_consulta(..., corpo)` com `consulta.get`, `consulta.adicionar` e `consulta.registrar*`. Exemplos: `doaj.py`, `pubmed.py`, `scielo.py`.
   - XML externo sempre com `base.ler_xml` (defusedxml), nunca `xml.etree.ElementTree.fromstring`.
3. Adaptar queries livres com `limpar_query_para_busca_livre` quando a API não suportar operadores booleanos e adicionar a chave de `delay` em `config.py`.
4. `mapear_item` devolve `RegistroBruto(titulo, resumo, autores, local, ano, url)`; a base aplica `scoring.avaliar_e_formatar_registro(...)`, preservando apenas metadados bibliográficos públicos.
5. Registrar o conector em `connectors/__init__.py` (`CONECTORES_DISPONIVEIS`, `BASES_ATIVAS_PADRAO`, `SUBGRUPOS_CONECTORES`) e em `query_adapter.py` (`INDEXER_SPECS`).
6. Criar testes unitários offline em `tests/` usando `unittest.mock` e payloads sintéticos.
7. Os testes de contrato em `tests/test_contrato_conectores.py` passam a cobrir o novo conector automaticamente ao registrá-lo em `CONECTORES_DISPONIVEIS`; acrescente só o teste do mapeamento específico da fonte.
