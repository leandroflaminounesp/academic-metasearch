---
name: add-oai-connector
description: Padroniza a adição de novos conectores gratuitos de busca acadêmica ou repositórios OAI-PMH de universidades mantendo rate limit, circuit breaker e ausência de chaves hardcoded.
---

# Skill: Adicionar Conector Gratuito ou Repositório OAI-PMH

Use esta skill quando o usuário pedir para incluir uma nova base acadêmica aberta ou um repositório institucional (ex.: universidades brasileiras via OAI-PMH).

## Passos Obrigatórios
1. **Verificar gratuidade e política de acesso:** Confirmar se a API é pública/gratuita ou usa protocolo aberto `OAI-PMH` (`oai_dc`). Nunca adicionar APIs pagas ou scraping agressivo sem autorização.
2. **Preferir configuração externa para OAI-PMH:** Se for um repositório universitário padrão OAI-PMH, adicionar apenas a entrada `CODIGO | URL` no arquivo de endpoints (`.txt`) em vez de duplicar código Python.
3. **Se for uma nova API REST:**
   - Criar módulo em `src/metasearch/connectors/<nome>.py` declarando uma `FonteRest` e chamando `consultar_fonte_rest(...)` de `connectors/base.py` (modelo: `zenodo.py`). A base já integra `deve_executar_api`, `respeitar_rate_limit`, `User-Agent` e o registro no log.
   - Utilizar `Settings` sem nenhuma chave hardcoded (adicionar o `delay` da fonte em `config.py`).
   - Mapear cada item em `RegistroBruto`; a base padroniza o retorno via `avaliar_e_formatar_registro(...)`.
   - Ler XML apenas com `base.ler_xml` (proteção defusedxml).
   - Registrar o conector em `CONECTORES_DISPONIVEIS` e documentar em `README.md` e `manifest.yaml`.
4. **Testar com dados sintéticos:** Criar um teste em `tests/` simulando o JSON/XML da resposta via `mock`.
