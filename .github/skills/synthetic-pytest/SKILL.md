---
name: synthetic-pytest
description: Cria testes unitários offline em pytest usando apenas dados sintéticos e mocks HTTP, evitando chamadas reais às APIs e exposição de credenciais.
---

# Skill: Escrever Testes Unitários Sintéticos (pytest)

Use esta skill para gerar ou atualizar testes na pasta `tests/`.

## Diretrizes
1. Utilizar exclusivamente dados sintéticos fictícios (ex.: títulos e autores fictícios de teste).
2. Simular respostas de rede (`requests.get`) com `unittest.mock.patch` ou `monkeypatch`.
3. Usar `tmp_path` do `pytest` para testar leitura de arquivos `.txt`, SQLite checkpoint e exportação `.csv`.
4. Verificar obrigatoriamente casos de erro (arquivo vazio, HTTP 403/429 acionando Circuit Breaker, ausência de chaves no `.env`).
5. Não desligar a proteção de rede de `tests/conftest.py`: qualquer teste que tente acessar a internet falha na hora (`RuntimeError`). Se isso acontecer, falta um mock — corrija o teste, não a proteção.
6. Para fluxos interativos, exercite cada etapa (`_etapa_*` em `interactive.py`) ou passo (`_passo_*` em `query_builder.py`) isoladamente, simulando o teclado com `patch("builtins.input", side_effect=...)` e conferindo a próxima etapa devolvida.
7. Validar executando `pytest -v` (e `ruff check .` e `mypy`, como no CI).
