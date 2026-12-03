---
name: offline-qa-and-spec-sync
description: Verificação de coerência entre código, Spec, manifesto, README e execução de testes offline com pytest.
---
# Skill: Auditoria Offline e Sincronização com a Spec

## Quando usar
Antes de finalizar qualquer alteração ou entrega do repositório.

## Checklist
1. Conferir se a contagem de conectores ativos e repositórios OAI-PMH em `connectors/__init__.py` e `data/oai_endpoints.example.txt` bate exatamente com `README.md`, `manifest.yaml`, `docs/specs/project_spec.md` e `interactive.py`.
2. Conferir se a versão do pacote em `src/metasearch/__init__.py`, `config.py` e `manifest.yaml` está unificada.
3. Garantir que o schema de saída continua exatamente com as 10 colunas especificadas em `project_spec.md`.
4. Confirmar ausência de chamadas HTTP reais nos testes e rodar `pytest -v` validando 100% de aprovação.
