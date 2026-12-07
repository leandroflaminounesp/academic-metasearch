---
name: offline-qa-and-spec-sync
description: Verificação de coerência entre código, Spec, manifesto, README e execução de testes offline com pytest.
---
# Skill: Auditoria Offline e Sincronização com a Spec

## Quando usar
Antes de finalizar qualquer alteração ou entrega do repositório.

## Checklist
1. Conferir se a contagem de conectores ativos e repositórios OAI-PMH em `connectors/__init__.py` e `data/oai_endpoints.example.txt` bate exatamente com `README.md`, `manifest.yaml`, `docs/specs/project_spec.md` e `interactive.py`.
2. Conferir se a versão do pacote em `src/metasearch/__init__.py` (fonte única: `pyproject.toml` e o `User-Agent` de `config.py` a leem dali) e `manifest.yaml` está unificada — `tests/test_empacotamento.py` falha se divergirem.
3. Garantir que o schema de saída continua exatamente com as 10 colunas especificadas em `project_spec.md`.
4. Confirmar ausência de chamadas HTTP reais nos testes (garantida por `tests/conftest.py`) e rodar `pytest -v` validando 100% de aprovação.
5. Rodar `ruff check .` e `mypy` (as mesmas checagens do CI em `.github/workflows/ci.yml`).
6. Atualizar a contagem de testes em `README.md`, `manifest.yaml` (`test_count`) e `docs/specs/project_spec.md`.
7. Se uma dependência mudar, atualizar juntos `pyproject.toml` e `requirements.txt`.
