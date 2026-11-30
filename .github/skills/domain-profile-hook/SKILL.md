---
name: domain-profile-hook
description: Orienta como estender ou conectar perfis temáticos e prosopografias externas no espaço reservado DomainProfile sem acoplar temas específicos ao motor genérico.
---

# Skill: Extensão do Espaço Reservado de Domínio / Prosopografia

Use esta skill quando o usuário quiser plugar uma prosopografia, lista de autores, vocabulário controlado ou regras anti-ruído específicas de uma pesquisa.

## Regras
1. **Nunca inserir listas temáticas diretamente em `pipeline.py` ou `connectors/`.**
2. Toda regra temática deve ser encapsulada em uma instância de `DomainProfile` (ou carregada de arquivo JSON externo via `--profile` em `loaders.py`).
3. O motor padrão (`DomainProfile` vazio/genérico) deve continuar funcionando apenas com o arquivo `.txt` de palavras-chave do usuário.
4. Garantir que exista um teste unitário validando o modo genérico (sem perfil) e o modo com perfil sintético mínimo.
