---
name: resilience-and-audit-guard
description: Proteção contra bloqueios anti-bot, privacidade em logs (LGPD) e mapeamento de erros E01–E08 no auditoria_apis.log.
---
# Skill: Blindagem de Resiliência e Auditoria

## Quando usar
Ao diagnosticar falhas HTTP, páginas HTML anti-bot, timeouts/SSL ou evoluir a observabilidade de `resilience.py` e `storage.py`.

## Passos
1. Garantir que páginas anti-bot (`Cloudflare`, `Anubis`, SPA `Next.js` retornando HTTP 200/202) sejam convertidas em erro lógico no Circuit Breaker.
2. Sanitizar detalhes antes de gravar log (`sanitizar_detalhe`) removendo tokens, `Bearer` e parâmetros sensíveis.
3. Mapear toda ocorrência final no `auditoria_apis.log` para os códigos `E01–E08` de `docs/specs/project_spec.md` para orientar o pesquisador.
4. Quando uma base se tornar persistentemente bloqueada em produção, rebaixá-la para legado em `connectors/__init__.py` sem quebrar testes existentes.
