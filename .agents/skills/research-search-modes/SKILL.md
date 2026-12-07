---
name: research-search-modes
description: Apoio metodológico para selecionar modos de busca (Focalizado, Híbrido PT+EN, Completo 18 fontes) e interpretar resultados/auditoria.
---
# Skill: Estratégias de Busca e Curadoria Pós-Execução

## Quando usar
Ao ajudar o pesquisador a estruturar descritores para `DESCRITORES_MODELO.txt` / Construtor Guiado ou interpretar `resultados_busca.xlsx` e `auditoria_apis.log`.

## Modos de Estratégia
1. **Modo Focalizado:** seleção de 1 subgrupo temático (`2a`, `3a`, `4a`, `5a`) ou base única com 1 a 2 blocos `AND` para validação rápida de termos.
2. **Modo Híbrido (Construtor Guiado PT+EN):** montagem booleana com controle de aspas e `NOT`, revisão ortográfica preservando siglas, um tema com os descritores em português e outro equivalente em inglês (digitados pelo pesquisador) e pré-visualização adaptada por indexador (`query_adapter.py`).
3. **Modo Completo:** seleção `[6] todos` (14 bases REST + 4 repositórios OAI-PMH), combinações amplas/esgotamento com termo-âncora e uso opcional de `--profile` (`DomainProfile` JSON) mantendo o núcleo genérico.
4. **Leitura Pós-Busca:** cruzar `Tokens_Capturados` e `Score_Confianca` da planilha com os diagnósticos `E01–E08` do `auditoria_apis.log` para decidir refinamentos sem perda de reprodutibilidade.
